"""« Préparer la démonstration » : journée réaliste pour les comptes de démonstration (aperçu uniquement)."""
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from auth import require_roles
from database import db
from demo import demo_enabled

router = APIRouter(prefix="/api/admin/demo", tags=["admin-demo"])
NEW_PATIENTS = [("demo.patient7@keneya.gn", "Hawa Bangoura", "+224621550007", "1988-03-14", "F"),
                ("demo.patient8@keneya.gn", "Sékou Condé", "+224621550008", "1979-09-02", "M"),
                ("demo.patient9@keneya.gn", "Aminata Barry", "+224621550009", "2001-06-21", "F")]


def _guard(request: Request) -> None:
    if not demo_enabled(request):
        raise HTTPException(404, "Indisponible")


@router.get("/available")
async def available(request: Request, user: dict = Depends(require_roles("admin"))):
    return {"enabled": demo_enabled(request)}


def _slot(dt: datetime) -> tuple[str, str, str]:
    dt = dt.replace(minute=dt.minute - dt.minute % 5, second=0, microsecond=0)
    return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"), (dt + timedelta(minutes=30)).strftime("%H:%M")


async def _patient(name: str) -> dict:
    p = await db.users.find_one({"role": "patient", "name": name, "is_demo_data": True})
    if not p:
        raise HTTPException(409, f"Patient de démonstration introuvable : {name}")
    return p


async def _new_patients() -> list[dict]:
    out = []
    for email, name, phone, birth, sex in NEW_PATIENTS:
        u = await db.users.find_one({"email": email})
        if not u:
            doc = {"email": email, "name": name, "role": "patient", "phone": phone, "birth_date": birth, "sex": sex,
                   "is_demo_data": True, "created_at": datetime.now(timezone.utc).isoformat()}
            doc["_id"] = (await db.users.insert_one(doc)).inserted_id
            u = doc
        out.append(u)
    return out


async def _clean(doctor: dict) -> None:
    """Aperçu uniquement (garde demo_enabled) : retire la journée précédente préparée et les rendez-vous de démo à venir."""
    ids = [a["id"] async for a in db.appointments.find({"demo_prep": True}, {"id": 1})]
    for col in ("consultations", "prescriptions", "medical_reports", "invoices", "receipts"):
        await db[col].delete_many({"demo_prep": True})
    await db.appointments.delete_many({"id": {"$in": ids}})
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    await db.appointments.delete_many({"doctor_id": doctor["id"], "is_demo_data": True, "date": {"$gte": today}, "status": {"$in": ["PENDING", "CONFIRMED", "ARRIVED", "IN_PROGRESS"]}})
    await db.consult_drafts.delete_many({"doctor_user_id": doctor["user_id"]})


async def _appt(doctor: dict, p: dict, dt: datetime, status: str, pay: str = "UNPAID", **extra) -> dict:
    date, start, end = _slot(dt)
    a = {"id": str(uuid.uuid4()), "doctor_id": doctor["id"], "doctor_name": doctor["name"], "doctor_user_id": doctor["user_id"],
         "specialty": doctor.get("specialty", "Médecin généraliste"), "mode": "IN_PERSON", "type": "SCHEDULED", "fee_gnf": 30000,
         "patient_id": str(p["_id"]), "patient_name": p["name"], "patient_phone": p.get("phone"), "date": date, "start_time": start,
         "end_time": end, "status": status, "payment_status": pay, "reason": "Consultation", "booked_by": "secretary",
         "created_at": (dt - timedelta(days=2)).isoformat(), "is_demo_data": True, "demo_prep": True, **extra}
    await db.appointments.insert_one(dict(a))
    return a


async def _docs(tpl: dict, a: dict, p: dict, at: datetime, draft: bool = False, with_rx: bool = True) -> None:
    """Copie d'une consultation modèle (ordonnance, compte rendu) rattachée au nouveau rendez-vous."""
    ref, iso = str(uuid.uuid4()), at.isoformat()
    rx_refs = []
    if with_rx:
        async for rx in db.prescriptions.find({"client_ref": {"$in": tpl.get("rx_client_refs") or []}}, {"_id": 0}):
            r = str(uuid.uuid4())
            rx.update({"id": str(uuid.uuid4()), "client_ref": r, "code": f"ORD-{secrets.token_hex(5).upper()}", "patient_id": str(p["_id"]),
                       "patient_name": p["name"], "patient_birth_date": p.get("birth_date"), "appointment_id": a["id"], "created_at": iso,
                       "valid_until": (at + timedelta(days=90)).isoformat(), "demo_prep": True})
            await db.prescriptions.insert_one(rx)
            rx_refs.append(r)
    async for cr in db.medical_reports.find({"consult_ref": tpl["client_ref"]}, {"_id": 0}):
        cr.update({"id": str(uuid.uuid4()), "consult_ref": ref, "patient_id": str(p["_id"]), "created_at": iso, "updated_at": iso, "demo_prep": True})
        if "patient_name" in cr:
            cr["patient_name"] = p["name"]
        if draft:
            cr.update({"status": "DRAFT"})
            for k in ("signature_hash", "validated_at", "sent_at"):
                cr.pop(k, None)
        else:
            cr.update({"validated_at": iso, "sent_at": iso})
        await db.medical_reports.insert_one(cr)
    c = {k: v for k, v in tpl.items() if k != "_id"}
    c.update({"id": str(uuid.uuid4()), "client_ref": ref, "appointment_id": a["id"], "patient_id": str(p["_id"]), "status": "DONE",
              "finished_at": iso, "rx_client_refs": rx_refs, "demo_prep": True})
    await db.consultations.insert_one(c)


async def _pay(doctor: dict, a: dict, at: datetime, clinic_address: str | None) -> None:
    iid, iso = str(uuid.uuid4()), at.isoformat()
    await db.invoices.insert_one({"id": iid, "doctor_id": a["doctor_id"], "patient_id": a["patient_id"], "patient_name": a["patient_name"], "appointment_id": a["id"],
                                  "amount_gnf": a["fee_gnf"], "amount_received_gnf": a["fee_gnf"], "change_gnf": 0, "due_gnf": a["fee_gnf"], "method": "CASH",
                                  "status": "SUCCESSFUL", "date": a["date"], "created_at": iso, "paid_at": iso, "reference": f"DS-{secrets.token_hex(4).upper()}",
                                  "declared": True, "partial": False, "demo_prep": True})
    await db.receipts.insert_one({"id": str(uuid.uuid4()), "invoice_id": iid, "doctor_id": a["doctor_id"], "doctor_name": doctor["name"], "clinic_address": clinic_address,
                                  "patient_id": a["patient_id"], "number": f"R-{a['date'].replace('-', '')}-{secrets.token_hex(3).upper()}", "date": iso, "method": "CASH",
                                  "amount_gnf": a["fee_gnf"], "amount_received_gnf": a["fee_gnf"], "change_gnf": 0, "due_gnf": a["fee_gnf"], "demo_prep": True})


@router.post("/prepare")
async def prepare(request: Request, user: dict = Depends(require_roles("admin"))):
    _guard(request)
    doctor = await db.doctors.find_one({"is_demo": True, "name": {"$regex": "Mariama Diallo"}}, {"_id": 0})
    if not doctor:
        raise HTTPException(409, "Médecin de démonstration introuvable")
    tpl = None
    async for c in db.consultations.find({"doctor_user_id": doctor["user_id"], "status": "DONE", "rx_client_refs.0": {"$exists": True}, "demo_prep": {"$ne": True}}, {"_id": 0}).sort("finished_at", -1):
        if await db.medical_reports.find_one({"consult_ref": c["client_ref"]}, {"_id": 1}):
            tpl = c
            break
    if not tpl:
        raise HTTPException(409, "Aucune consultation modèle avec ordonnance et compte rendu")
    addr = (await db.receipts.find_one({"doctor_id": doctor["id"], "clinic_address": {"$ne": None}}, {"_id": 0, "clinic_address": 1}) or {}).get("clinic_address")
    await _clean(doctor)
    now = datetime.now(timezone.utc)
    aissatou, fatoumata, mamadou, ibrahima, kadiatou = [await _patient(n) for n in ("Aissatou Bah", "Fatoumata Sylla", "Mamadou Camara", "Ibrahima Keita", "Kadiatou Diallo")]
    news = await _new_patients()
    for p, back in ((aissatou, 120), (fatoumata, 90)):
        t = now - timedelta(minutes=back)
        a = await _appt(doctor, p, t, "COMPLETED", "PAID", arrived_at=(t - timedelta(minutes=5)).isoformat(), completed_at=(t + timedelta(minutes=25)).isoformat())
        await _docs(tpl, a, p, t + timedelta(minutes=25))
        await _pay(doctor, a, t + timedelta(minutes=27), addr)
    t = now - timedelta(minutes=60)
    a = await _appt(doctor, mamadou, t, "COMPLETED", "UNPAID", arrived_at=(t - timedelta(minutes=5)).isoformat(), completed_at=(t + timedelta(minutes=25)).isoformat())
    await _docs(tpl, a, mamadou, t + timedelta(minutes=25), draft=True, with_rx=False)
    await _appt(doctor, ibrahima, now - timedelta(minutes=15), "ARRIVED", arrived_at=(now - timedelta(minutes=10)).isoformat())
    for p, ahead in zip(news, (30, 60, 120)):
        await _appt(doctor, p, now + timedelta(minutes=ahead), "CONFIRMED")
    tomorrow = (now + timedelta(days=1)).replace(hour=10, minute=0)
    await _appt(doctor, kadiatou, tomorrow, "CONFIRMED")
    return {"ok": True, "date": now.strftime("%Y-%m-%d"), "appointments": 8}
