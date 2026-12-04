"""Écran de consultation : « Terminer la consultation » enregistre le dossier, envoie l'ordonnance et clôt le RDV."""
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from database import db
from auth import require_roles
from cabinet import assert_active_doctor
from care import assert_care, doctor_profile_id
from notify import notify_user
from routers.records import RecordIn, ClinicalNoteIn, save_record, push_note, dec_fields, enc_fields, NOTE_FIELDS
from routers.prescriptions import share as share_rx, ShareIn, _decrypt as rx_decrypt
from security import encrypt_json, decrypt_json
from auth import get_current_user

router = APIRouter(prefix="/api/consultations", tags=["consultations"])


def _control(c: dict | None) -> dict | None:
    """Contrôle choisi : délai (jours, libellé) et rendez-vous éventuel."""
    if not c or not c.get("days"):
        return None
    return {"days": int(c["days"]), "label": str(c.get("label") or "")[:40], "appointment_id": c.get("appointment_id"),
            "date": c.get("date"), "start_time": c.get("start_time")}


@router.get("/mine/control-advice")
async def control_advice(user: dict = Depends(require_roles("patient"))):
    """Contrôles conseillés sans rendez-vous (espace patient, avec un bouton pour réserver)."""
    out = []
    async for c in db.consultations.find({"patient_id": str(user["_id"]), "status": "DONE", "control.days": {"$gt": 0}, "control.appointment_id": None},
                                         {"_id": 0, "doctor_user_id": 1, "doctor_name": 1, "control": 1, "finished_at": 1}).sort("finished_at", -1).limit(3):
        doc = await db.doctors.find_one({"user_id": c["doctor_user_id"]}, {"_id": 0, "id": 1})
        if doc and not await db.appointments.find_one({"doctor_id": doc["id"], "patient_id": str(user["_id"]), "date": {"$gte": (c.get("finished_at") or "")[:10]},
                                                        "status": {"$in": ["PENDING", "CONFIRMED", "ARRIVED", "COMPLETED"]}, "created_at": {"$gt": c.get("finished_at") or ""}}):
            out.append({"doctor_id": doc["id"], "doctor_name": c.get("doctor_name"), "label": c["control"].get("label"), "finished_at": c.get("finished_at")})
    return {"items": out[:1]}


class FinishIn(BaseModel):
    client_ref: str = Field(min_length=8, max_length=64)
    patient_id: str
    appointment_id: str | None = None
    record: RecordIn
    motif: str = ""
    note: str = ""
    diagnosis: str = ""
    icd10: str = Field(default="", max_length=200)
    rx_client_refs: list[str] = []
    followup: str = Field(default="", max_length=200)
    control: dict | None = None


REASONS = {"SAISIE": "Erreur de saisie", "COMPLEMENT": "Complément d'information", "TRAITEMENT": "Erreur de traitement", "AUTRE": "Autre"}


class ReviseIn(BaseModel):
    reason_kind: str = Field(pattern="^(SAISIE|COMPLEMENT|TRAITEMENT|AUTRE)$")
    reason_text: str = Field(default="", max_length=500)
    record: RecordIn
    motif: str = ""
    note: str = ""
    diagnosis: str = ""
    icd10: str = Field(default="", max_length=200)
    rx_client_refs: list[str] = []
    amount_gnf: int | None = Field(default=None, ge=0, le=100_000_000)
    base_version: int | None = Field(default=None, ge=1)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

async def _send_rx(refs: list[str], patient: dict | None, user: dict) -> list[dict]:
    if not refs:
        return []
    channel = "WHATSAPP" if (patient or {}).get("notify_channel", "WHATSAPP") == "WHATSAPP" else "SMS"
    sent = []
    async for rx in db.prescriptions.find({"doctor_id": str(user["_id"]), "client_ref": {"$in": refs},
                                           "status": {"$ne": "CANCELLED"}}, {"_id": 0, "id": 1, "code": 1}):
        try:
            res = await share_rx(rx["id"], ShareIn(channel=channel), user)
            sent.append({"code": rx["code"], "status": res["status"]})
        except HTTPException as e:
            sent.append({"code": rx["code"], "status": "failed", "error": e.detail})
    return sent


async def _close_appt(appointment_id: str | None, patient_id: str, user: dict) -> str | None:
    did = await doctor_profile_id(user)
    q = {"doctor_id": did, "patient_id": patient_id, "status": {"$in": ["ARRIVED", "CONFIRMED", "PENDING", "PAST"]}}
    if appointment_id:
        q["id"] = appointment_id
    else:
        q["date"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    a = await db.appointments.find_one(q, {"_id": 0, "id": 1}, sort=[("start_time", -1)])
    now = datetime.now(timezone.utc)
    if not a:
        if appointment_id:
            return None
        # Consultation sans rendez-vous : une ligne d'agenda « Terminé » est créée pour la Caisse (reste à payer).
        doc = await db.doctors.find_one({"id": did}, {"_id": 0, "consultation_fee_gnf": 1})
        pu = await db.users.find_one({"_id": ObjectId(patient_id)}, {"name": 1, "phone": 1}) if ObjectId.is_valid(patient_id) else None
        aid = str(uuid.uuid4())
        await db.appointments.insert_one({"id": aid, "doctor_id": did, "patient_id": patient_id, "patient_name": (pu or {}).get("name") or "Patient",
                                          "patient_phone": (pu or {}).get("phone"), "date": now.strftime("%Y-%m-%d"), "start_time": now.strftime("%H:%M"),
                                          "status": "COMPLETED", "completed_at": now.isoformat(), "payment_status": "UNPAID",
                                          "fee_gnf": (doc or {}).get("consultation_fee_gnf") or 0, "source": "consultation_sans_rdv", "created_at": now.isoformat()})
        return aid
    await db.appointments.update_one({"id": a["id"]}, {"$set": {"status": "COMPLETED",
                                                               "completed_at": now.isoformat()}})
    return a["id"]


@router.post("/finish")
async def finish(body: FinishIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    if body.record.patient_id != body.patient_id:
        raise HTTPException(400, "Patient incohérent")
    acc = await assert_care(user, body.patient_id, log=False)
    if body.appointment_id and await db.consultations.find_one({"appointment_id": body.appointment_id, "status": "DONE", "client_ref": {"$ne": body.client_ref}}):
        raise HTTPException(409, "Cette consultation est déjà terminée.")
    key = {"client_ref": body.client_ref, "doctor_user_id": str(user["_id"])}
    await db.consultations.create_index([("client_ref", 1), ("doctor_user_id", 1)], unique=True)
    try:
        await db.consultations.insert_one({**key, "status": "PROCESSING"})
    except DuplicateKeyError:
        prev = await db.consultations.find_one(key, {"_id": 0})
        if prev and prev.get("status") != "DONE":
            raise HTTPException(503, "Consultation en cours d'enregistrement : nouvel essai automatique.")
        return prev
    try:
        res = await _finish_work(body, acc, user, key)
        await db.consult_drafts.delete_one({"doctor_user_id": str(user["_id"]), "patient_id": body.patient_id})
        return res
    except Exception:
        await db.consultations.delete_one({**key, "status": "PROCESSING"})
        raise


async def _finish_work(body: FinishIn, acc: dict, user: dict, key: dict) -> dict:
    await save_record(body.record, acc, user)
    if body.note or body.motif or body.diagnosis:
        await push_note(ClinicalNoteIn(patient_id=body.patient_id, note=body.note, diagnosis=body.diagnosis,
                                       motif=body.motif, icd10=body.icd10, client_ref=body.client_ref), user, acc)
    patient = await db.users.find_one({"_id": ObjectId(body.patient_id)}) if ObjectId.is_valid(body.patient_id) else None
    rx = await _send_rx(body.rx_client_refs, patient, user)
    appt_id = await _close_appt(body.appointment_id, body.patient_id, user)
    draft = await db.consult_drafts.find_one({"doctor_user_id": str(user["_id"]), "patient_id": body.patient_id}, {"started_at": 1})
    summary = None
    if patient:
        res = await notify_user(patient, f"DocSoins : votre consultation avec {user.get('name')} est terminée. "
                                         "Le résumé est disponible dans votre espace DocSoins (Mon DMP).",
                                subject="Consultation terminée")
        summary = res.get("phone")
    doc = {"id": str(uuid.uuid4()), "client_ref": body.client_ref, "doctor_user_id": str(user["_id"]), "doctor_name": user.get("name"),
           "patient_id": body.patient_id, "appointment_id": appt_id, "prescriptions": rx, "summary_sms": summary,
           "rx_client_refs": body.rx_client_refs, "followup": body.followup, "control": _control(body.control), "enc_vitals": encrypt_json(body.record.vitals.model_dump()), "version": 1,
           "status": "DONE", "started_at": (draft or {}).get("started_at"), "finished_at": _now()}
    await db.consultations.update_one(key, {"$set": doc})
    return doc


# ---------------- Consultation modifiable en versions (archives en lecture seule) ----------------
async def _latest_rx(refs: list[str], doctor_uid: str) -> list[dict]:
    out = []
    async for rx in db.prescriptions.find({"doctor_id": doctor_uid, "client_ref": {"$in": refs or ["-"]}}, {"_id": 0}):
        seen = 0
        while rx.get("superseded_by") and seen < 20:
            nxt = await db.prescriptions.find_one({"id": rx["superseded_by"]}, {"_id": 0})
            if not nxt:
                break
            rx, seen = nxt, seen + 1
        if rx["id"] not in {r["id"] for r in out}:
            d = rx_decrypt(rx)
            out.append({"id": rx["id"], "code": rx["code"], "version": rx.get("version") or 1, "status": d.get("status"),
                        "items": d.get("items") or [], "notes": d.get("notes") or "", "client_ref": rx.get("client_ref"),
                        "validity_days": rx.get("validity_days"), "renewals": rx.get("renewals") or 0})
    return out


async def _snapshot(c: dict) -> dict:
    rec = await db.patient_records.find_one({"patient_id": c["patient_id"]}, {"clinical_notes": 1})
    note = next((n for n in (rec or {}).get("clinical_notes", []) if n.get("client_ref") == c["client_ref"]), None)
    fields = dec_fields(note.get("fields")) if note else {}
    report = await db.medical_reports.find_one({"consult_ref": c["client_ref"]}, {"_id": 0}, sort=[("created_at", -1)])
    paid = [i async for i in db.invoices.find({"appointment_id": c["appointment_id"], "status": "SUCCESSFUL"}, {"_id": 0})] if c.get("appointment_id") else []
    return {**{k: fields.get(k, "") for k in NOTE_FIELDS}, "vitals": decrypt_json(c.get("enc_vitals")) or {}, "followup": c.get("followup") or "", "control": c.get("control"),
            "prescriptions": await _latest_rx(c.get("rx_client_refs") or [], c["doctor_user_id"]),
            "report": {"id": report["id"], "version": report.get("version"), "status": report.get("status"),
                       "sections": decrypt_json(report.get("enc")) or []} if report else None,
            "payment": {"total_gnf": sum(i["amount_gnf"] for i in paid),
                        "lines": [{"reference": i["reference"], "amount_gnf": i["amount_gnf"], "kind": i.get("kind", "PAIEMENT"),
                                   "method": i.get("method"), "at": i.get("paid_at")} for i in paid]}}


def _summary(c: dict) -> dict:
    return {k: c.get(k) for k in ("id", "client_ref", "patient_id", "appointment_id", "started_at", "finished_at", "version", "modified_at",
                                  "modified_reason", "doctor_name")} | {"version": c.get("version") or 1}


async def _own_consult(cid: str, user: dict) -> dict:
    c = await db.consultations.find_one({"id": cid, "status": "DONE"}, {"_id": 0})
    if not c or c.get("doctor_user_id") != str(user["_id"]):
        raise HTTPException(404, "Consultation introuvable ou modifiable seulement par le médecin qui l'a faite")
    return c


@router.get("/patient/{patient_id}")
async def list_mine(patient_id: str, user: dict = Depends(require_roles("doctor"))):
    items = await db.consultations.find({"patient_id": patient_id, "doctor_user_id": str(user["_id"]), "status": "DONE"},
                                        {"_id": 0}).sort("finished_at", -1).to_list(100)
    rec = await db.patient_records.find_one({"patient_id": patient_id}, {"clinical_notes": 1})
    notes = {n.get("client_ref"): dec_fields(n.get("fields"), ("motif", "diagnosis")) for n in (rec or {}).get("clinical_notes", []) if n.get("client_ref")}
    out = []
    for c in items:
        n = notes.get(c["client_ref"], {})
        docs = (["Ordonnance"] if c.get("rx_client_refs") else []) + (["Compte rendu"] if await db.medical_reports.count_documents({"consult_ref": c["client_ref"]}) else []) \
            + (["Reçu"] if c.get("appointment_id") and await db.invoices.count_documents({"appointment_id": c["appointment_id"], "status": "SUCCESSFUL"}) else [])
        a = await db.appointments.find_one({"id": c.get("appointment_id")}, {"_id": 0, "start_time": 1, "date": 1}) if c.get("appointment_id") else None
        out.append({**_summary(c), "start_time": (a or {}).get("start_time"), "date": (c.get("finished_at") or c.get("started_at") or "")[:10] or (a or {}).get("date"),
                    "motif": n.get("motif") or "", "diagnosis": n.get("diagnosis") or "", "documents": docs, "status_label": "Terminée"})
    # Clinique : une ligne par visite réellement commencée (RDV ou sans RDV) avec ce médecin.
    from clinic_permissions import VISIT_LABELS
    visits = await db.clinic_visits.find({"patient_id": patient_id, "doctor_user_id": str(user["_id"]), "status": {"$nin": ["a_venir", "arrive", "prepare", "pret", "absent", "annule"]}},
                                         {"_id": 0, "id": 1, "date": 1, "time": 1, "motif": 1, "clinic_id": 1, "status": 1, "kind": 1, "appointment_id": 1}).sort("date", -1).to_list(100)
    linked = {v.get("appointment_id") for v in visits if v.get("appointment_id")}
    out = [x for x in out if not x.get("appointment_id") or x["appointment_id"] not in linked]
    for v in visits:
        cd = await db.clinic_consults.find_one({"clinic_id": v.get("clinic_id"), "visit_id": v["id"]}, {"data": 1})
        data = (decrypt_json(cd.get("data")) or {}) if cd else {}
        mx = data.get("motif_exam") or ""
        mline = next((ln.split(" : ", 1)[1] for ln in mx.split("\n") if ln.startswith("Motif : ")), None) if "Motif : " in mx else (mx.split("\n")[0] if mx else None)
        out.append({"id": v["id"], "date": v.get("date"), "start_time": v.get("time"), "motif": (mline or v.get("motif") or "").strip(), "diagnosis": data.get("diagnosis", ""),
                    "documents": [], "clinic_visit": True, "status_label": "Terminée" if v["status"] == "termine" else VISIT_LABELS.get(v["status"], v["status"]), "kind": v.get("kind")})
    out.sort(key=lambda x: x.get("date") or "", reverse=True)
    return {"items": out}


@router.get("/by-appointment/{appointment_id}")
async def by_appointment(appointment_id: str, user: dict = Depends(require_roles("doctor"))):
    c = await db.consultations.find_one({"appointment_id": appointment_id, "doctor_user_id": str(user["_id"]), "status": "DONE"}, {"_id": 0})
    if not c:
        raise HTTPException(404, "Aucune consultation terminée pour ce rendez-vous")
    return _summary(c)


@router.get("/{cid}")
async def get_consult(cid: str, user: dict = Depends(require_roles("doctor"))):
    c = await _own_consult(cid, user)
    return {**_summary(c), "current": await _snapshot(c)}


async def _archive(c: dict, version: int, at: str, author: str, reason: str, snap: dict):
    await db.consultation_versions.create_index([("consultation_id", 1), ("version", 1)], unique=True)
    try:
        await db.consultation_versions.insert_one({"id": str(uuid.uuid4()), "consultation_id": c["id"], "patient_id": c["patient_id"],
                                                   "version": version, "at": at, "author": author, "reason": reason,
                                                   "enc": encrypt_json(snap)})
    except DuplicateKeyError:
        pass


@router.post("/{cid}/revise")
async def revise(cid: str, body: ReviseIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    c = await _own_consult(cid, user)
    if body.record.patient_id != c["patient_id"]:
        raise HTTPException(400, "Patient incohérent")
    if body.reason_kind == "AUTRE" and len(body.reason_text.strip()) < 3:
        raise HTTPException(422, "Précisez le motif de la modification")
    acc = await assert_care(user, c["patient_id"], log=False)
    cur = c.get("version") or 1
    if body.base_version and body.base_version != cur:
        raise HTTPException(409, "Cette consultation vient d'être modifiée : rechargez-la puis réessayez.")
    version = cur + 1
    now = _now()
    # Réservation atomique du numéro de version (deux modifications simultanées ne peuvent pas créer la même vN).
    vq = {"$or": [{"version": cur}, {"version": {"$exists": False}}]} if cur == 1 else {"version": cur}
    if not (await db.consultations.update_one({"id": cid, **vq}, {"$set": {"version": version}})).modified_count:
        raise HTTPException(409, "Cette consultation vient d'être modifiée : rechargez-la puis réessayez.")
    try:
        return await _revise_work(c, body, user, acc, version, now)
    except Exception:
        await db.consultations.update_one({"id": cid, "version": version}, {"$set": {"version": cur}})
        raise


async def _revise_work(c: dict, body: ReviseIn, user: dict, acc: dict, version: int, now: str) -> dict:
    cid = c["id"]
    if version == 2:
        await _archive(c, 1, c.get("finished_at"), c.get("doctor_name") or user.get("name"), "Version initiale", await _snapshot(c))
    reason = REASONS[body.reason_kind] + (f" : {body.reason_text.strip()}" if body.reason_text.strip() else "")
    new_fields = enc_fields({k: getattr(body, k) for k in NOTE_FIELDS})
    res = await db.patient_records.update_one({"patient_id": c["patient_id"], "clinical_notes.client_ref": c["client_ref"]},
                                              {"$set": {"clinical_notes.$.fields": new_fields, "clinical_notes.$.version": version,
                                                        "clinical_notes.$.modified_at": now, "clinical_notes.$.consultation_id": cid, "updated_at": now}})
    if not res.matched_count and (body.note or body.motif or body.diagnosis):
        await push_note(ClinicalNoteIn(patient_id=c["patient_id"], note=body.note, diagnosis=body.diagnosis, motif=body.motif,
                                       icd10=body.icd10, client_ref=c["client_ref"]), user, acc)
    await save_record(body.record, acc, user, history=False)
    new_refs = [r for r in body.rx_client_refs if r not in (c.get("rx_client_refs") or [])]
    refs = (c.get("rx_client_refs") or []) + new_refs
    emailed = []
    async for rx in db.prescriptions.find({"doctor_id": str(user["_id"]), "client_ref": {"$in": new_refs or ["-"]}, "status": {"$ne": "CANCELLED"}}, {"_id": 0, "id": 1, "code": 1}):
        try:
            r = await share_rx(rx["id"], ShareIn(channel="EMAIL"), user)
            emailed.append({"code": rx["code"], "status": r.get("status")})
        except HTTPException as e:
            emailed.append({"code": rx["code"], "status": "failed", "error": e.detail})
    adjustment = None
    if body.amount_gnf is not None and c.get("appointment_id"):
        paid = sum([i["amount_gnf"] async for i in db.invoices.find({"appointment_id": c["appointment_id"], "status": "SUCCESSFUL"}, {"amount_gnf": 1})])
        diff = body.amount_gnf - paid
        if paid and diff:
            from routers.billing import _record_in_journal
            did = await doctor_profile_id(user)
            adjustment = {"id": str(uuid.uuid4()), "reference": f"ADJ-{uuid.uuid4().hex[:8].upper()}", "doctor_id": did,
                          "appointment_id": c["appointment_id"], "patient_id": c["patient_id"],
                          "patient_name": (await db.users.find_one({"_id": ObjectId(c["patient_id"])}, {"name": 1}) or {}).get("name"),
                          "method": "CASH", "kind": "COMPLEMENT" if diff > 0 else "REMBOURSEMENT", "amount_gnf": diff,
                          "amount_received_gnf": diff, "change_gnf": 0, "status": "SUCCESSFUL", "consultation_version": version,
                          "date": now[:10], "cashier_id": str(user["_id"]), "created_at": now, "paid_at": now}
            await db.invoices.insert_one(dict(adjustment))
            await _record_in_journal(did, adjustment["date"], "CASH", diff)
            adjustment.pop("_id", None)
    await db.consultations.update_one({"id": cid}, {"$set": {"version": version, "modified_at": now, "modified_reason": reason,
                                                             "rx_client_refs": refs, "enc_vitals": encrypt_json(body.record.vitals.model_dump())}})
    c = await db.consultations.find_one({"id": cid}, {"_id": 0})
    snap = await _snapshot(c)
    await _archive(c, version, now, user.get("name"), reason, snap)
    if emailed:
        patient = await db.users.find_one({"_id": ObjectId(c["patient_id"])})
        if patient:
            await notify_user(patient, f"DocSoins : {user.get('name')} a modifié votre consultation. La nouvelle ordonnance vous a été envoyée par e-mail.",
                              subject="Consultation modifiée")
    return {**_summary(c), "current": snap, "emailed": emailed, "adjustment": adjustment}


@router.get("/{cid}/versions")
async def versions(cid: str, user: dict = Depends(get_current_user)):
    c = await db.consultations.find_one({"id": cid, "status": "DONE"}, {"_id": 0})
    uid = str(user["_id"])
    if not c or uid not in (c.get("doctor_user_id"), c.get("patient_id")):
        raise HTTPException(404, "Consultation introuvable")
    items = await db.consultation_versions.find({"consultation_id": cid}, {"_id": 0}).sort("version", 1).to_list(100)
    return {"items": [{"version": v["version"], "at": v["at"], "author": v["author"], "reason": v["reason"],
                       "snapshot": decrypt_json(v["enc"]) or {}} for v in items], "read_only": True}

