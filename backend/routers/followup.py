"""Prochain rendez-vous (contrôle) : créneaux libres du médecin, suggestion IA, réservation confirmée par le médecin,
lien patient pour annuler ou déplacer."""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from ai_control import ai_guard, record_use
from cabinet import assert_active_doctor
from care import assert_care, doctor_profile_id
from patient_notify import _patient_sms
from routers.appointments import BookIn, _create_appointment, _cancel_block, _move_block, _move, _starts_at, _notify, do_cancel
from patient_notify import cancelled_by_patient
from routers.schedules import ensure_day_slots
import report_ai

router = APIRouter(prefix="/api/followup", tags=["followup"])
DATE = r"^\d{4}-\d{2}-\d{2}$"


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


async def _free_days(did: str, start, max_days: int = 3, span: int = 14, min_start: datetime | None = None) -> list[dict]:
    now = min_start or datetime.now(timezone.utc)
    days = []
    for i in range(span):
        date = (start + timedelta(days=i)).isoformat()
        await ensure_day_slots(did, date)
        free = await db.slots.find({"doctor_id": did, "date": date, "is_booked": False}, {"_id": 0}).sort("start_time", 1).to_list(60)
        free = [s for s in free if _starts_at(s) > now]
        if free:
            days.append({"date": date, "slots": free})
        if len(days) == max_days:
            break
    return days


@router.get("/slots")
async def slots(from_date: str = Query(pattern=DATE), user: dict = Depends(require_roles("doctor"))):
    did = await doctor_profile_id(user)
    start = max(datetime.strptime(from_date, "%Y-%m-%d").date(), datetime.now(timezone.utc).date())
    days = await _free_days(did, start)
    d = await db.doctors.find_one({"id": did}, {"_id": 0, "consultation_fee_gnf": 1}) or {}
    return {"days": days, "default_fee_gnf": d.get("consultation_fee_gnf", 0)}


class SuggestIn(BaseModel):
    note: str = Field(default="", max_length=8000)
    motif: str = Field(default="", max_length=2000)


@router.post("/suggest")
async def suggest(body: SuggestIn, user: dict = Depends(require_roles("doctor"))):
    state = await ai_guard(user)
    text = f"{body.motif}\n{body.note}".strip()
    if not text:
        return {"days": None, "quote": None}
    try:
        res = await report_ai.followup(report_ai.scrub(text, None, None))
    except Exception:
        raise HTTPException(502, "Assistant de rédaction indisponible")
    await record_use(user, "suivi", state)
    return res


class BookFollowIn(BaseModel):
    patient_id: str
    slot_id: str | None = None
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    fee_gnf: int = Field(ge=0, le=100_000_000)


@router.post("/book")
async def book(body: BookFollowIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    await assert_care(user, body.patient_id, log=False)
    patient = await db.users.find_one({"_id": ObjectId(body.patient_id), "role": "patient"}) if ObjectId.is_valid(body.patient_id) else None
    if not patient:
        raise HTTPException(404, "Patient introuvable")
    did = await doctor_profile_id(user)
    if not body.slot_id:
        now_hm = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        try:
            datetime.strptime(f"{body.date} {body.start_time}", "%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            raise HTTPException(400, "Date ou heure invalide.")
        if f"{body.date} {body.start_time}" <= now_hm:
            raise HTTPException(400, "Choisissez un créneau ou saisissez une date et une heure à venir.")
        same = await db.slots.find_one({"doctor_id": did, "date": body.date, "start_time": body.start_time}, {"_id": 0, "id": 1, "is_booked": 1})
        if same and same.get("is_booked"):
            raise HTTPException(409, "Vous avez déjà un rendez-vous à cette heure.")
        if same:
            body.slot_id = same["id"]
        else:
            h, m = map(int, body.start_time.split(":"))
            end = f"{(h * 60 + m + 30) // 60 % 24:02d}:{(m + 30) % 60:02d}"
            body.slot_id = str(uuid.uuid4())
            await db.slots.insert_one({"id": body.slot_id, "doctor_id": did, "date": body.date, "start_time": body.start_time,
                                       "end_time": end, "is_booked": False, "manual": True})
    slot = await db.slots.find_one({"id": body.slot_id}, {"_id": 0, "doctor_id": 1})
    if not slot or slot["doctor_id"] != did:
        raise HTTPException(400, "Créneau invalide")
    appt = await _create_appointment(BookIn(slot_id=body.slot_id, mode="IN_PERSON", reason="Contrôle"), patient, booked_by="doctor", staff=user)
    token = secrets.token_urlsafe(24)
    extra = {"type": "FOLLOW_UP", "fee_gnf": body.fee_gnf, "manage_token_hash": _hash(token)}
    if body.fee_gnf == 0:
        extra["payment_status"] = "FREE"
    await db.appointments.update_one({"id": appt["id"]}, {"$set": extra})
    appt.update(extra)
    link = f"{os.environ['FRONTEND_URL'].rstrip('/')}/rdv/{token}"
    price = "gratuit" if body.fee_gnf == 0 else f"{body.fee_gnf:,} GNF à régler au cabinet".replace(",", " ")
    from patient_notify import title_name, dmy, hfr
    dname = appt.get("doctor_name") or ((await db.doctors.find_one({"id": appt["doctor_id"]}, {"_id": 0, "name": 1})) or {}).get("name") or ""
    status = await _patient_sms(appt, f"DocSoins : rendez-vous de contrôle confirmé avec {title_name(dname)} le {dmy(appt['date'])} à {hfr(appt['start_time'])}. "
                                      f"Tarif : {price}. Annuler ou déplacer : {link}")
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"last_notification": {"sms": status, "kind": "followup"}}})
    appt.pop("manage_token_hash", None)
    appt.pop("_manage_token", None)
    return {**appt, "sms": status}


async def _by_token(token: str) -> dict:
    a = await db.appointments.find_one({"manage_token_hash": _hash(token)}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Lien invalide ou expiré")
    return a


@router.get("/manage/{token}")
async def manage(token: str):
    a = await _by_token(token)
    now = datetime.now(timezone.utc)
    move_block = _move_block(a, _starts_at(a), now)
    slots = []
    if not move_block:
        earliest = now + timedelta(hours=48)
        start = max(earliest.date(), _starts_at(a).date() - timedelta(days=7))
        slots = [s for d in await _free_days(a["doctor_id"], start, max_days=6, span=21, min_start=earliest) for s in d["slots"]][:60]
    return {"doctor_name": a["doctor_name"], "date": a["date"], "start_time": a["start_time"], "status": a["status"],
            "fee_gnf": a.get("fee_gnf", 0), "cancel_block": _cancel_block(a, _starts_at(a), now), "move_block": move_block,
            "slots": slots}


@router.post("/manage/{token}/cancel")
async def manage_cancel(token: str):
    a = await _by_token(token)
    reason = _cancel_block(a, _starts_at(a), datetime.now(timezone.utc))
    if reason:
        raise HTTPException(400, reason)
    await do_cancel(a, "patient_sms", None)
    await cancelled_by_patient(a)
    return {"status": "CANCELLED"}


class MoveIn(BaseModel):
    slot_id: str


@router.post("/manage/{token}/move")
async def manage_move(token: str, body: MoveIn, background: BackgroundTasks):
    a = await _by_token(token)
    reason = _move_block(a, _starts_at(a), datetime.now(timezone.utc))
    if reason:
        raise HTTPException(400, reason)
    moved = await _move(a, body.slot_id, "patient_sms")
    background.add_task(_notify, moved, {}, "moved")
    return {"date": moved["date"], "start_time": moved["start_time"], "status": moved["status"]}
