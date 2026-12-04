"""Caisse virtuelle : encaissement Cash / Mobile Money (Push USSD + Webhook async)."""
import os
import uuid
import hmac
import json
import asyncio
import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from cabinet import assert_cabinet, scope_doctor_filter
from djomy import djomy_live, direct_payment, payment_link, payment_status, guinea_local, valid_webhook, SUBMERCHANT_READY
from patient_notify import sms_payment_confirmed
from routers.receipts import create_receipt
from settings_store import get_settings
from routers.subscriptions import handle_djomy_subscription

router = APIRouter(prefix="/api/billing", tags=["billing"])

PAY_METHODS = ("CASH", "ORANGE_MONEY", "MTN_MOMO", "CARD")
MOBILE_METHODS = ("ORANGE_MONEY", "MTN_MOMO")
JOURNAL_FIELDS = {"CASH": "total_cash", "ORANGE_MONEY": "total_orange_money", "MTN_MOMO": "total_mtn_momo", "CARD": "total_card"}


def _journal_total(j: dict) -> int:
    return sum(j.get(f, 0) for f in JOURNAL_FIELDS.values())
INVOICE_STATUS = ("PENDING", "SUCCESSFUL", "FAILED")


def _clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


async def _record_in_journal(doctor_id: str, date: str, method: str, amount: int, invoice_id: str | None = None):
    field = JOURNAL_FIELDS[method]
    original = date
    # Une caisse clôturée ne se rouvre jamais : le paiement tardif va dans la caisse du jour suivant.
    for _ in range(60):
        if not await db.daily_cash_journals.find_one({"doctor_id": doctor_id, "date": date, "status": "CLOSED"}, {"_id": 1}):
            break
        date = (datetime.strptime(date, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    if date != original and invoice_id:
        await db.invoices.update_one({"id": invoice_id}, {"$set": {"date": date, "original_date": original,
                                     "late_note": f"Paiement du {original[8:10]}/{original[5:7]} reçu après clôture"}})
    existing = await db.daily_cash_journals.find_one({"doctor_id": doctor_id, "date": date})
    if not existing:
        await db.daily_cash_journals.insert_one({
            "id": str(uuid.uuid4()), "doctor_id": doctor_id, "date": date,
            "total_cash": 0, "total_orange_money": 0, "total_mtn_momo": 0, "total_card": 0,
            "count": 0, "status": "OPEN", "closed_at": None, "bordereau_number": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    await db.daily_cash_journals.update_one(
        {"doctor_id": doctor_id, "date": date},
        {"$inc": {field: amount, "count": 1}},
    )
    return date


async def _confirm_appointment(appointment_id: str | None, invoice_id: str):
    if not appointment_id:
        return
    await db.appointments.update_one({"id": appointment_id}, {"$set": {"payment_status": "PAID", "invoice_id": invoice_id}})
    await db.appointments.update_one({"id": appointment_id, "status": {"$nin": ["ARRIVED", "COMPLETED"]}},
                                     {"$set": {"status": "CONFIRMED"}})
    appt = await db.appointments.find_one({"id": appointment_id}, {"_id": 0})
    if appt:
        asyncio.create_task(sms_payment_confirmed(appt))


async def _mark_invoice_paid(invoice: dict):
    res = await db.invoices.update_one(
        {"id": invoice["id"], "status": "PENDING"},
        {"$set": {"status": "SUCCESSFUL", "paid_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.modified_count == 0:
        return
    await _record_in_journal(invoice["doctor_id"], invoice["date"], invoice["method"], invoice["amount_gnf"], invoice["id"])
    await _confirm_appointment(invoice.get("appointment_id"), invoice["id"])


# --------------------------- Cash ---------------------------
async def _assert_appt(appointment_id: str | None, doctor_id: str):
    if appointment_id and not await db.appointments.find_one({"id": appointment_id, "doctor_id": doctor_id}, {"_id": 1}):
        raise HTTPException(403, "Ce rendez-vous n'appartient pas à ce médecin")


class CashIn(BaseModel):
    doctor_id: str
    amount_gnf: int
    amount_received_gnf: int
    patient_name: str
    patient_id: str | None = None
    appointment_id: str | None = None
    method: str = "CASH"
    client_ref: str | None = None
    partial: bool = False
    note: str | None = Field(default=None, max_length=120)


async def consult_online_allowed() -> bool:
    """Paiement en ligne des consultations : uniquement avec le versement direct au médecin (Djomy sous-marchands)."""
    return SUBMERCHANT_READY and bool((s := await get_settings()).get("online_payment_enabled")) and bool(s.get("subscription_payments_enabled"))


ONLINE_OFF = "Paiement en ligne des consultations désactivé : le patient paie directement le médecin."


async def method_active(method: str, doctor_id: str | None = None) -> bool:
    if doctor_id:
        return method in await doctor_methods(doctor_id)
    return bool(((await get_settings()).get("payment_methods_active") or {"CASH": True}).get(method))


async def doctor_methods(doctor_id: str) -> list[str]:
    """Moyens activés par le médecin dans Mon cabinet (Encaissement)."""
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "payment_methods": 1})
    return [m for m in ((d or {}).get("payment_methods") or ["CASH"]) if m in JOURNAL_FIELDS] or ["CASH"]


@router.get("/methods/{doctor_id}")
async def get_doctor_methods(doctor_id: str, user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    await assert_cabinet(user, doctor_id)
    return {"active": await doctor_methods(doctor_id)}
@router.post("/cash")
async def pay_cash(body: CashIn, user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    await assert_cabinet(user, body.doctor_id)
    if body.client_ref:
        prev = await db.invoices.find_one({"client_ref": body.client_ref, "doctor_id": body.doctor_id})
        if prev:
            return _clean(prev)
    await _assert_appt(body.appointment_id, body.doctor_id)
    if body.method not in JOURNAL_FIELDS:
        raise HTTPException(400, "Méthode invalide")
    if not await method_active(body.method, body.doctor_id):
        raise HTTPException(400, "Ce moyen de paiement n'est pas activé dans Mon cabinet")
    due = body.amount_gnf
    if body.appointment_id:
        appt = await db.appointments.find_one({"id": body.appointment_id}, {"_id": 0, "fee_gnf": 1})
        fee = int((appt or {}).get("fee_gnf") or 0)
        if fee:
            got = sum(i.get("amount_gnf", 0) for i in await db.invoices.find({"appointment_id": body.appointment_id, "status": "SUCCESSFUL"}, {"_id": 0, "amount_gnf": 1}).to_list(50))
            if fee - got <= 0:
                raise HTTPException(400, "Cette consultation est déjà réglée")
            if body.amount_gnf > fee - got:
                body.amount_gnf = due = fee - got
    if body.partial:
        if not 0 < body.amount_received_gnf < body.amount_gnf:
            raise HTTPException(400, "Montant du paiement partiel invalide")
        body.amount_gnf = body.amount_received_gnf
    if body.method != "CASH":
        body.amount_received_gnf = body.amount_gnf
    if body.amount_received_gnf < body.amount_gnf:
        raise HTTPException(400, "Le montant reçu est insuffisant")
    invoice = {
        "id": str(uuid.uuid4()),
        "reference": ("CASH-" if body.method == "CASH" else "DECL-") + uuid.uuid4().hex[:8].upper(),
        "doctor_id": body.doctor_id,
        "appointment_id": body.appointment_id,
        "patient_name": body.patient_name,
        "patient_id": body.patient_id,
        "method": body.method,
        "declared": body.method != "CASH",
        "amount_gnf": body.amount_gnf,
        "amount_received_gnf": body.amount_received_gnf,
        "change_gnf": body.amount_received_gnf - body.amount_gnf,
        "phone": None,
        "status": "SUCCESSFUL",
        "date": _today(),
        "cashier_id": str(user["_id"]),
        "client_ref": body.client_ref,
        "partial": body.partial,
        "note": (body.note or "").strip() or None,
        "due_gnf": due,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "paid_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.invoices.insert_one(dict(invoice))
    invoice["date"] = await _record_in_journal(invoice["doctor_id"], invoice["date"], body.method, invoice["amount_gnf"], invoice["id"])
    invoice["late_note"] = (await db.invoices.find_one({"id": invoice["id"]}, {"late_note": 1}) or {}).get("late_note")
    if body.partial and body.appointment_id:
        await db.appointments.update_one({"id": body.appointment_id}, {"$set": {"payment_status": "PARTIAL", "invoice_id": invoice["id"]},
                                                                       "$inc": {"paid_gnf": body.amount_gnf}})
    else:
        await _confirm_appointment(body.appointment_id, invoice["id"])
    await create_receipt(invoice)
    return _clean(invoice)


# --------------------------- Push USSD Mobile Money ---------------------------
class PushIn(BaseModel):
    doctor_id: str
    amount_gnf: int
    method: str  # ORANGE_MONEY | MTN_MOMO
    phone: str = ""
    patient_name: str
    patient_id: str | None = None
    appointment_id: str | None = None


async def _simulate_operator_callback(invoice_id: str, delay: float = 6.0):
    """Simulation de la confirmation asynchrone de l'opérateur (en l'absence de clés API réelles).

    En production, l'opérateur appellerait POST /api/billing/webhook à la place.
    """
    await asyncio.sleep(delay)
    inv = await db.invoices.find_one({"id": invoice_id})
    if not inv or inv["status"] != "PENDING":
        return
    # 90% de succès pour la démo
    success = (int(hashlib.sha256(invoice_id.encode()).hexdigest(), 16) % 10) != 0
    if success:
        await _mark_invoice_paid(inv)
    else:
        await db.invoices.update_one({"id": invoice_id},
                                     {"$set": {"status": "FAILED", "failure_reason": "Code PIN non confirmé par le client"}})


def _mm_invoice(doctor_id: str, amount: int, method: str, phone: str, patient_name: str,
                patient_id: str | None, appointment_id: str | None, initiator: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "reference": {"ORANGE_MONEY": "OM-", "MTN_MOMO": "MM-", "CARD": "CB-"}[method] + uuid.uuid4().hex[:8].upper(),
        "doctor_id": doctor_id, "appointment_id": appointment_id,
        "patient_name": patient_name, "patient_id": patient_id,
        "method": method, "amount_gnf": amount, "phone": phone,
        "ussd_code": {"ORANGE_MONEY": "*144#", "MTN_MOMO": "*135#"}.get(method),
        "status": "PENDING", "date": _today(), "cashier_id": initiator,
        "created_at": datetime.now(timezone.utc).isoformat(), "paid_at": None,
    }


async def _start_mobile_money(invoice: dict, online: bool = False) -> dict:
    """Djomy si configuré (Push USSD direct en caisse, lien de paiement en téléconsultation), sinon SIMULÉ."""
    live = djomy_live()
    if live and (online or invoice["method"] == "CARD"):
        back = os.environ["FRONTEND_URL"].rstrip("/") + ("/patient" if online else "/caisse")
        invoice.update(await payment_link(invoice["amount_gnf"], invoice["reference"], back, invoice["method"]), provider="DJOMY")
    elif live:
        invoice.update(await direct_payment(invoice["amount_gnf"], invoice["method"], invoice["phone"], invoice["reference"]), provider="DJOMY")
    else:
        invoice["provider"] = "SIMULATED"
    await db.invoices.insert_one(dict(invoice))
    if not live:
        asyncio.create_task(_simulate_operator_callback(invoice["id"]))
    return _clean(invoice)


@router.post("/push-ussd")
async def push_ussd(body: PushIn, user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    await assert_cabinet(user, body.doctor_id)
    await _assert_appt(body.appointment_id, body.doctor_id)
    if not await consult_online_allowed():
        raise HTTPException(403, ONLINE_OFF)
    if body.method not in (*MOBILE_METHODS, "CARD"):
        raise HTTPException(400, "Méthode de paiement invalide")
    phone = guinea_local(body.phone) if body.method in MOBILE_METHODS else (body.phone or "")
    invoice = _mm_invoice(body.doctor_id, body.amount_gnf, body.method, phone, body.patient_name,
                          body.patient_id, body.appointment_id, str(user["_id"]))
    return await _start_mobile_money(invoice)


class OnlinePayIn(BaseModel):
    appointment_id: str
    method: str
    phone: str = ""


@router.post("/online-pay")
async def online_pay(body: OnlinePayIn, user: dict = Depends(require_roles("patient"))):
    """Tunnel téléconsultation : le patient paie son RDV vidéo par Mobile Money avant la consultation."""
    if not await consult_online_allowed():
        raise HTTPException(403, ONLINE_OFF)
        raise HTTPException(400, "Le paiement en ligne n'est pas activé")
    if body.method not in (*MOBILE_METHODS, "CARD"):
        raise HTTPException(400, "Méthode de paiement invalide")
    appt = await db.appointments.find_one({"id": body.appointment_id, "patient_id": str(user["_id"])}, {"_id": 0})
    if not appt or appt.get("mode") != "VIDEO":
        raise HTTPException(404, "Téléconsultation introuvable")
    if appt.get("payment_status") == "PAID" or appt.get("status") not in ("PENDING", "CONFIRMED"):
        raise HTTPException(400, "Ce rendez-vous ne peut plus être payé")
    if await db.invoices.find_one({"appointment_id": appt["id"], "status": "PENDING"}):
        raise HTTPException(400, "Un paiement est déjà en cours pour ce rendez-vous")
    invoice = _mm_invoice(appt["doctor_id"], appt["fee_gnf"], body.method,
                          guinea_local(body.phone) if body.method in MOBILE_METHODS else (body.phone or ""), appt["patient_name"],
                          appt["patient_id"], appt["id"], str(user["_id"]))
    invoice["channel"] = "ONLINE"
    return await _start_mobile_money(invoice, online=True)


@router.get("/online-pay/{invoice_id}")
async def online_pay_status(invoice_id: str, user: dict = Depends(require_roles("patient"))):
    inv = await db.invoices.find_one({"id": invoice_id, "patient_id": str(user["_id"])}, {"_id": 0, "pay_id": 0})
    if not inv:
        raise HTTPException(404, "Paiement introuvable")
    return inv


@router.post("/djomy-webhook")
async def djomy_webhook(request: Request):
    """Callback Djomy : signature HMAC (X-Webhook-Signature v1:hex) puis re-vérification du statut auprès de Djomy."""
    if not djomy_live():
        raise HTTPException(503, "Djomy non configuré")
    raw = await request.body()
    if not valid_webhook(raw, request.headers.get("x-webhook-signature", "")):
        raise HTTPException(401, "Signature HMAC invalide")
    try:
        event = json.loads(raw) or {}
    except json.JSONDecodeError:
        raise HTTPException(400, "Corps JSON invalide")
    if event.get("eventId"):
        res = await db.webhook_events.update_one({"eventId": event["eventId"]}, {"$setOnInsert": {
            "eventId": event["eventId"], "received_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
        if not res.upserted_id:
            return {"status": "duplicate"}
    data = (event.get("data") or {}).get("payment") or event.get("data") or {}
    tx = data.get("transactionId")
    ref = data.get("merchantPaymentReference") or data.get("merchantReference")
    if ref and ref.startswith("SUB-"):
        try:
            await handle_djomy_subscription(ref)
        except Exception:
            if event.get("eventId"):
                await db.webhook_events.delete_one({"eventId": event["eventId"]})  # Djomy pourra renvoyer l'événement
            raise
        return {"status": "ok"}
    query = {"pay_id": tx} if tx else {"reference": ref}
    inv = await db.invoices.find_one({**query, "status": "PENDING"}) if (tx or ref) else None
    if not inv:
        return {"status": "ignored"}
    status = await payment_status(tx) if tx else "PENDING"
    if status == "SUCCESS":
        await _mark_invoice_paid(inv)
    elif status in ("FAILED", "CANCELLED", "TIMEOUT"):
        await db.invoices.update_one({"id": inv["id"], "status": "PENDING"}, {"$set": {"status": "FAILED", "failure_reason": "Paiement refusé (Djomy)"}})
    return {"status": "processed"}


@router.get("/invoices/{invoice_id}")
async def get_invoice(invoice_id: str, user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    inv = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not inv:
        raise HTTPException(404, "Facture introuvable")
    await assert_cabinet(user, inv["doctor_id"])
    return inv


@router.get("/invoices")
async def list_invoices(doctor_id: str | None = None, date: str | None = None, from_date: str | None = None, to_date: str | None = None,
                        user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    query: dict = await scope_doctor_filter(user, doctor_id)
    if from_date and to_date:
        query["date"] = {"$gte": from_date, "$lte": to_date}
    else:
        query["$or"] = [{"date": date or _today()}, {"original_date": date or _today()}]
    items = await db.invoices.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)
    return {"items": items}


METHOD_FR = {"CASH": "Espèces", "ORANGE_MONEY": "Orange Money", "MTN_MOMO": "MTN MoMo", "CARD": "Carte / PayCard"}


@router.get("/journal/export.xlsx")
async def export_journal_xlsx(doctor_id: str, date: str | None = None,
                              user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    """Journal de caisse du jour au format Excel (une ligne par encaissement réussi)."""
    from io import BytesIO
    from openpyxl import Workbook
    from fastapi.responses import StreamingResponse
    date = date or _today()
    await assert_cabinet(user, doctor_id)
    invs = await db.invoices.find({"doctor_id": doctor_id, "date": date, "status": "SUCCESSFUL"}, {"_id": 0}).sort("created_at", 1).to_list(1000)
    wb = Workbook()
    ws = wb.active
    ws.title = "Journal"
    ws.append(["Date", "Heure", "Patient", "Moyen", "Montant (GNF)", "Reçu (GNF)", "Rendu (GNF)", "Référence", "Note"])
    for i in invs:
        at = (i.get("paid_at") or i.get("created_at") or "")
        hour = datetime.fromisoformat(at).astimezone(timezone.utc).strftime("%H:%M") if at else ""
        ws.append([date, hour, i.get("patient_name"), METHOD_FR.get(i.get("method"), i.get("method")), i.get("amount_gnf", 0),
                   i.get("amount_received_gnf", i.get("amount_gnf", 0)), i.get("change_gnf", 0), i.get("reference"), i.get("late_note") or ""])
    ws.append([])
    ws.append(["TOTAL", "", "", "", sum(i.get("amount_gnf", 0) for i in invs)])
    for col, w in zip("ABCDEFGHI", (12, 8, 28, 16, 15, 13, 13, 18, 36)):
        ws.column_dimensions[col].width = w
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="journal_{date}.xlsx"'})


# --------------------------- Webhook async opérateur ---------------------------
@router.post("/webhook")
async def mobile_money_webhook(request: Request):
    """Réception des notifications de paiement des opérateurs Mobile Money.

    Sécurité : signature HMAC-SHA256 du corps brut (header X-Signature),
    idempotence via event_id unique.
    """
    raw = await request.body()
    secret = os.environ["MOBILE_MONEY_WEBHOOK_SECRET"]
    signature = request.headers.get("X-Signature", "")
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(401, "Signature HMAC invalide")

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(400, "Corps JSON invalide")

    event_id = payload.get("event_id")
    reference = payload.get("reference")
    status = payload.get("status")  # SUCCESSFUL | FAILED
    if not event_id or not reference:
        raise HTTPException(400, "event_id et reference requis")

    # Idempotence : rejeter les événements déjà traités.
    try:
        await db.webhook_events.insert_one({"event_id": event_id, "received_at": datetime.now(timezone.utc).isoformat()})
    except Exception:
        return {"status": "duplicate_ignored"}

    inv = await db.invoices.find_one({"reference": reference})
    if not inv:
        raise HTTPException(404, "Facture introuvable pour cette référence")
    if inv["status"] != "PENDING":
        return {"status": "already_processed"}

    if status == "SUCCESSFUL":
        await _mark_invoice_paid(inv)
    else:
        await db.invoices.update_one({"id": inv["id"]},
                                     {"$set": {"status": "FAILED", "failure_reason": payload.get("reason", "Échec opérateur")}})
    return {"status": "processed"}


# --------------------------- Journal de caisse journalier ---------------------------
@router.get("/journal")
async def get_journal(doctor_id: str, date: str | None = None,
                      user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    date = date or _today()
    await assert_cabinet(user, doctor_id)
    j = await db.daily_cash_journals.find_one({"doctor_id": doctor_id, "date": date}, {"_id": 0})
    if not j:
        j = {"doctor_id": doctor_id, "date": date, "total_cash": 0, "total_orange_money": 0,
             "total_mtn_momo": 0, "total_card": 0, "count": 0, "status": "OPEN", "closed_at": None, "bordereau_number": None}
    j.setdefault("total_card", 0)
    j["total_gnf"] = _journal_total(j)
    return j


class CloseIn(BaseModel):
    doctor_id: str
    date: str | None = None
    counted_cash_gnf: int | None = Field(default=None, ge=0, le=10_000_000_000)


@router.post("/journal/close")
async def close_journal(body: CloseIn, user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    date = body.date or _today()
    await assert_cabinet(user, body.doctor_id)
    j = await db.daily_cash_journals.find_one({"doctor_id": body.doctor_id, "date": date})
    if not j:
        raise HTTPException(400, "Aucune transaction à clôturer pour cette journée")
    if j["status"] == "CLOSED":
        raise HTTPException(400, "La caisse est déjà clôturée pour cette journée")
    bordereau = "BORD-" + date.replace("-", "") + "-" + uuid.uuid4().hex[:5].upper()
    res = await db.daily_cash_journals.update_one(
        {"doctor_id": body.doctor_id, "date": date, "status": {"$ne": "CLOSED"}},
        {"$set": {"status": "CLOSED", "closed_at": datetime.now(timezone.utc).isoformat(),
                  "bordereau_number": bordereau, "closed_by": str(user["_id"]),
                  **({"counted_cash_gnf": body.counted_cash_gnf, "cash_gap_gnf": body.counted_cash_gnf - int(j.get("total_cash") or 0)}
                     if body.counted_cash_gnf is not None else {})}},
    )
    if not res.matched_count:
        raise HTTPException(400, "La caisse est déjà clôturée pour cette journée")
    j = await db.daily_cash_journals.find_one({"doctor_id": body.doctor_id, "date": date}, {"_id": 0})
    j.setdefault("total_card", 0)
    j["total_gnf"] = _journal_total(j)
    return j


@router.get("/journals")
async def list_journals(doctor_id: str | None = None, date: str | None = None, status: str | None = "CLOSED",
                        user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    """Historique des bordereaux (clôturés par défaut), filtrable par médecin et par date."""
    q: dict = await scope_doctor_filter(user, doctor_id)
    if status:
        q["status"] = status
    if date:
        q["date"] = date
    items = await db.daily_cash_journals.find(q, {"_id": 0}).sort("date", -1).to_list(300)
    names = {d["id"]: d["name"] for d in await db.doctors.find({}, {"_id": 0, "id": 1, "name": 1}).to_list(500)}
    for j in items:
        j["doctor_name"] = names.get(j["doctor_id"], "Médecin inconnu")
        j.setdefault("total_card", 0)
        j["total_gnf"] = _journal_total(j)
    return {"items": items}


@router.get("/monthly-report")
async def monthly_report(doctor_id: str, month: str,
                         user: dict = Depends(require_roles("secretary", "admin", "doctor"))):
    """Récapitulatif comptable mensuel d'un cabinet (month = 'YYYY-MM')."""
    await assert_cabinet(user, doctor_id)
    journals = await db.daily_cash_journals.find(
        {"doctor_id": doctor_id, "date": {"$regex": f"^{month}"}}, {"_id": 0}
    ).sort("date", 1).to_list(100)
    doc = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "name": 1})
    days = []
    tot_cash = tot_om = tot_mtn = tot_card = tot_count = 0
    for j in journals:
        g = _journal_total(j)
        days.append({
            "date": j["date"], "cash": j["total_cash"], "orange_money": j["total_orange_money"],
            "mtn_momo": j["total_mtn_momo"], "card": j.get("total_card", 0), "total": g, "count": j["count"],
            "status": j["status"], "bordereau_number": j.get("bordereau_number"),
        })
        tot_cash += j["total_cash"]; tot_om += j["total_orange_money"]; tot_mtn += j["total_mtn_momo"]
        tot_card += j.get("total_card", 0); tot_count += j["count"]
    return {
        "doctor_id": doctor_id,
        "doctor_name": doc.get("name") if doc else "Médecin inconnu",
        "month": month,
        "days": days,
        "totals": {"cash": tot_cash, "orange_money": tot_om, "mtn_momo": tot_mtn, "card": tot_card,
                   "total": tot_cash + tot_om + tot_mtn + tot_card, "count": tot_count},
    }
