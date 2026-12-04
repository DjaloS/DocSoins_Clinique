"""Agendas (slots) et rendez-vous (appointments)."""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Query
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, require_roles
from settings_store import get_settings
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import BackgroundTasks
from cabinet import assert_cabinet, scope_doctor_filter
from patient_notify import sms_moved, sms_payment_confirmed, cancelled_by_cabinet, cancelled_by_patient
from routers.waitlist import slot_freed, close_entry
from routers.clinics import clinic_address

router = APIRouter(prefix="/api/appointments", tags=["appointments"])
slots_router = APIRouter(prefix="/api/slots", tags=["slots"])

APPT_STATUS = ("PENDING", "CONFIRMED", "ARRIVED", "COMPLETED", "CANCELLED", "NO_SHOW", "PAST")
HIDDEN_STATUS = ("RESCHEDULED",)
APPT_MODE = ("IN_PERSON", "VIDEO")


def _clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


BOOKING_DAYS = 14


async def _taken_times(doctor_ids: set, dates: set) -> set:
    """Heures déjà occupées par un rendez-vous actif (même sans créneau lié)."""
    if not doctor_ids:
        return set()
    rows = await db.appointments.find({"doctor_id": {"$in": list(doctor_ids)}, "date": {"$in": list(dates)},
                                       "status": {"$nin": ["CANCELLED", "RESCHEDULED", "NO_SHOW"]}}, {"_id": 0, "doctor_id": 1, "date": 1, "start_time": 1}).to_list(5000)
    return {(a["doctor_id"], a["date"], a["start_time"]) for a in rows}


async def upcoming_free_slots(doctor_id: str | None = None, date: str | None = None) -> list[dict]:
    """Créneaux libres à partir de maintenant (Africa/Conakry = UTC+0) sur les 14 prochains jours ouvrés."""
    now = datetime.now(timezone.utc)
    today, hhmm = now.date().isoformat(), now.strftime("%H:%M")
    query = {"is_booked": False, "date": {"$gte": today}}
    if doctor_id:
        query["doctor_id"] = doctor_id
    if date:
        query["date"] = date if date >= today else "0000-00-00"
    items = await db.slots.find(query, {"_id": 0}).sort([("date", 1), ("start_time", 1)]).to_list(600)
    items = [s for s in items if s["date"] > today or s["start_time"] > hhmm]
    taken = await _taken_times({s["doctor_id"] for s in items}, {s["date"] for s in items})
    items = [s for s in items if (s["doctor_id"], s["date"], s["start_time"]) not in taken]
    days = sorted({s["date"] for s in items})[:BOOKING_DAYS]
    return [s for s in items if s["date"] in days]


@slots_router.get("")
async def list_slots(doctor_id: str, date: str | None = None):
    return {"items": await upcoming_free_slots(doctor_id, date)}


class BookIn(BaseModel):
    slot_id: str
    mode: str = "IN_PERSON"
    reason: str = ""
    client_ref: str | None = None
    record_consent: bool | None = None


CANCEL_REASONS = ("Médecin absent", "Urgence", "Cabinet fermé", "Autre")
LATE_HOURS = 2


@router.post("/book")
async def book(body: BookIn, background: BackgroundTasks, user: dict = Depends(get_current_user)):
    if user.get("is_profile_incomplete"):
        raise HTTPException(403, "Complétez votre profil (téléphone et date de naissance) avant de réserver")
    if body.client_ref:
        prev = await db.appointments.find_one({"client_ref": body.client_ref, "patient_id": str(user["_id"])}, {"_id": 0})
        if prev:
            return prev
    from routers.doctors import _public_query
    slot = await db.slots.find_one({"id": body.slot_id}, {"doctor_id": 1})
    if slot and not await db.doctors.count_documents({"id": slot["doctor_id"], **await _public_query()}):
        raise HTTPException(403, "Ce médecin n'accepte pas encore de réservation en ligne. Choisissez un autre médecin dans l'annuaire.")
    appt = await _create_appointment(body, user, booked_by="patient", consent=("appointment", user) if body.record_consent else None)
    background.add_task(_notify, dict(appt), user, "created")
    appt.pop("_manage_token", None)
    return appt


async def _notify(appt: dict, patient: dict, kind: str):
    # Paiement direct au médecin : la confirmation part dès la réservation (e-mail + notification).
    if kind == "moved":
        await sms_moved(appt)
    elif kind == "created" and appt.get("status") in ("CONFIRMED", "PENDING"):
        await sms_payment_confirmed(appt)


async def _create_appointment(body: BookIn, patient: dict, booked_by: str, staff: dict | None = None, consent: tuple | None = None) -> dict:
    if body.mode not in APPT_MODE:
        raise HTTPException(400, "Mode invalide")
    slot = await db.slots.find_one({"id": body.slot_id})
    if not slot or slot.get("is_booked") or (slot["doctor_id"], slot["date"], slot["start_time"]) in await _taken_times({slot["doctor_id"]}, {slot["date"]}):
        raise HTTPException(400, "Ce créneau n'est plus disponible")
    doctor = await db.doctors.find_one({"id": slot["doctor_id"], "is_verified_by_admin": True}, {"_id": 0})
    if not doctor or (booked_by == "patient" and doctor.get("is_demo") and os.environ.get("SHOW_DEMO_DOCTORS") != "true"):
        raise HTTPException(404, "Médecin introuvable")
    from subscription_lock import assert_bookable
    await assert_bookable(doctor)
    if staff:
        await assert_cabinet(staff, doctor["id"])

    if body.mode == "VIDEO":
        settings = await get_settings()
        video_ok = settings.get("video_teleconsultation_enabled") and doctor.get("is_telemed_approved") and doctor.get("telemed_active_by_user")
        if not video_ok:
            raise HTTPException(400, "La téléconsultation vidéo n'est pas disponible pour ce médecin")
        prepay = False  # paiement direct au médecin : pas de prépaiement en ligne via DocSoins
    else:
        prepay = False
    # Créneau déjà passé : enregistré directement comme RDV passé pour garder des listes cohérentes.
    is_past = _starts_at(slot) <= datetime.now(timezone.utc)
    status = "PAST" if is_past else ("PENDING" if prepay else "CONFIRMED")
    prepay = prepay and not is_past
    appt = {
        "id": str(uuid.uuid4()),
        "slot_id": body.slot_id,
        "doctor_id": doctor["id"],
        "doctor_name": doctor["name"],
        "patient_id": str(patient["_id"]),
        "patient_name": patient["name"],
        "patient_phone": patient.get("phone"),
        "date": slot["date"],
        "start_time": slot["start_time"],
        "end_time": slot.get("end_time"),
        "mode": body.mode,
        "reason": body.reason,
        "status": status,
        "online_payment_required": prepay,
        "fee_gnf": doctor.get("consultation_fee_gnf", 0),
        "payment_status": "PENDING",
        "invoice_id": None,
        "booked_by": booked_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if getattr(body, "client_ref", None):
        appt["client_ref"] = body.client_ref
    if consent:
        from consent import consent_state, consent_entry
        if (await consent_state(appt["patient_id"], doctor["id"]))["show"]:
            appt["record_consent"] = consent_entry(consent[0], consent[1])
    token = secrets.token_urlsafe(24)
    appt["manage_token_hash"] = hashlib.sha256(token.encode()).hexdigest()
    res = await db.slots.update_one({"id": body.slot_id, "is_booked": False}, {"$set": {"is_booked": True}})
    if res.modified_count == 0:
        raise HTTPException(400, "Ce créneau n'est plus disponible")
    await db.appointments.insert_one(dict(appt))
    await close_entry(doctor["id"], appt["patient_id"])
    appt.pop("manage_token_hash")
    appt["_manage_token"] = token
    return _clean(appt)


class StaffBookIn(BookIn):
    patient_id: str
    oral_consent: bool = False
    admin_note: str = Field("", max_length=200)
    visit_type: str = "SCHEDULED"
    confirm_same_day: bool = False


async def _clinic_doctor(user_id: str | None) -> bool:
    """Médecin membre actif d'une clinique : l'accueil et l'infirmier gèrent l'arrivée."""
    return bool(user_id and await db.clinic_members.find_one({"user_id": user_id, "status": "ACTIVE", "roles": "medecin"}, {"_id": 1}))


STAFF = ("doctor", "secretary", "admin")


@router.post("/staff-book")
async def staff_book(body: StaffBookIn, background: BackgroundTasks, user: dict = Depends(require_roles("doctor", "secretary"))):
    try:
        patient = await db.users.find_one({"_id": ObjectId(body.patient_id), "role": "patient"})
    except (InvalidId, TypeError):
        patient = None
    if not patient:
        raise HTTPException(404, "Patient introuvable")
    if user["role"] in ("doctor", "secretary"):
        from routers.patients import can_book
        if not await can_book(user, body.patient_id):
            raise HTTPException(403, "Patient non suivi par votre cabinet : recherchez-le par son téléphone ou son e-mail exact.")
    slot = await db.slots.find_one({"id": body.slot_id}, {"_id": 0, "doctor_id": 1, "date": 1})
    if slot and not body.confirm_same_day:
        doc = await db.doctors.find_one({"id": slot["doctor_id"]}, {"_id": 0, "user_id": 1})
        if await _clinic_doctor((doc or {}).get("user_id")):
            prev = await db.appointments.find_one({"patient_id": body.patient_id, "doctor_id": slot["doctor_id"], "date": slot["date"],
                                                   "status": {"$nin": ["CANCELLED", "RESCHEDULED", "NO_SHOW"]}}, {"_id": 0, "start_time": 1}, sort=[("start_time", 1)])
            if prev:
                h, m = prev["start_time"][:5].split(":")
                from zoneinfo import ZoneInfo
                when = "aujourd'hui" if slot["date"] == datetime.now(ZoneInfo("Africa/Conakry")).strftime("%Y-%m-%d") else f"le {slot['date'][8:]}/{slot['date'][5:7]}"
                raise HTTPException(409, {"code": "same_day", "message": f"Ce patient a déjà un rendez-vous {when} à {int(h)} h {m}. Continuer ?"})
    appt = await _create_appointment(body, patient, booked_by=user["role"], staff=user, consent=("oral", user) if body.oral_consent else None)
    extra = {"type": "FOLLOW_UP" if body.visit_type == "FOLLOW_UP" else "SCHEDULED", **({"admin_note": body.admin_note.strip()} if body.admin_note.strip() else {})}
    await db.appointments.update_one({"id": appt["id"]}, {"$set": extra})
    appt.update(extra)
    background.add_task(_notify, dict(appt), patient, "created")
    appt.pop("_manage_token", None)
    return {k: v for k, v in appt.items() if k in SEC_FIELDS} if user["role"] == "secretary" else appt


async def _staff_appt(appt_id: str, user: dict) -> dict:
    a = await db.appointments.find_one({"id": appt_id}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Rendez-vous introuvable")
    if user["role"] == "admin":
        raise HTTPException(403, "L'admin modifie un rendez-vous seulement depuis l'administration")
    await assert_cabinet(user, a["doctor_id"])
    if a["status"] not in ("PENDING", "CONFIRMED"):
        raise HTTPException(400, "Rendez-vous non modifiable")
    return a


class StaffCancelIn(BaseModel):
    reason: str
    detail: str = Field("", max_length=200)


async def do_cancel(a: dict, by: str, reason: str | None) -> None:
    """Annule, libère le créneau et note si l'annulation est tardive (moins de 2 h avant)."""
    now = datetime.now(timezone.utc)
    late = _starts_at(a) - now < timedelta(hours=LATE_HOURS)
    await db.appointments.update_one({"id": a["id"]}, {"$set": {"status": "CANCELLED", "cancelled_by": by, "cancel_reason": reason or None,
                                                             "cancel_late": late, "cancelled_at": now.isoformat()}})
    await db.waitlist.update_many({"appointment_id": a["id"], "active": True}, {"$set": {"active": False, "closed_at": now.isoformat()}})
    if a.get("slot_id"):
        await db.slots.update_one({"id": a["slot_id"]}, {"$set": {"is_booked": False}})
        slot_freed(a["slot_id"])


@router.post("/{appt_id}/staff-cancel")
async def staff_cancel(appt_id: str, body: StaffCancelIn, background: BackgroundTasks, user: dict = Depends(require_roles(*STAFF))):
    if body.reason not in CANCEL_REASONS:
        raise HTTPException(400, "Choisissez le motif de l'annulation")
    a = await _staff_appt(appt_id, user)
    if a.get("payment_status") == "PAID":
        raise HTTPException(400, "Rendez-vous payé, non remboursable : déplacez-le")
    reason = f"{body.reason} : {body.detail.strip()}" if body.detail.strip() else body.reason
    await do_cancel(a, user["role"], reason)
    background.add_task(cancelled_by_cabinet, a, body.reason)
    return {"id": appt_id, "status": "CANCELLED"}


@router.get("/patient-history/{patient_id}")
async def patient_history(patient_id: str, user: dict = Depends(require_roles("doctor", "secretary"))):
    """Information seulement : annulations tardives (moins de 2 h) et absences de ce patient dans le cabinet."""
    q = await scope_doctor_filter(user, None)
    late = await db.appointments.count_documents({**q, "patient_id": patient_id, "status": "CANCELLED", "cancel_late": True, "cancelled_by": {"$in": ["patient", "patient_sms"]}})
    absent = await db.appointments.count_documents({**q, "patient_id": patient_id, "status": "NO_SHOW"})
    return {"late_cancellations": late, "no_shows": absent}


@router.get("/patient/{patient_id}")
async def patient_appointments(patient_id: str, doctor_id: str | None = None, user: dict = Depends(require_roles("doctor", "secretary"))):
    """Rendez-vous d'un patient dans le cabinet : à venir et passés (fiche patient)."""
    q = await scope_doctor_filter(user, None if user["role"] == "doctor" else doctor_id)
    if user["role"] == "doctor":
        my = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1})
        q = {"doctor_id": my["id"] if my else "__none__"}
    items = await db.appointments.find({**q, "patient_id": patient_id, "status": {"$nin": list(HIDDEN_STATUS)}}, {"_id": 0}).sort([("date", -1), ("start_time", -1)]).to_list(200)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    up = [a for a in items if a["status"] in ("PENDING", "CONFIRMED", "ARRIVED") and f"{a['date']}T{a['start_time']}" >= now[:10] + "T00:00"]
    ids = {a["id"] for a in up}
    if user["role"] == "secretary":
        up, items = [sec_view(a) for a in up], [sec_view(a) for a in items]
    return {"upcoming": sorted(up, key=lambda a: (a["date"], a["start_time"])), "past": [a for a in items if a["id"] not in ids]}


class MoveIn(BaseModel):
    slot_id: str


@router.post("/{appt_id}/staff-reschedule")
async def staff_reschedule(appt_id: str, body: MoveIn, background: BackgroundTasks, user: dict = Depends(require_roles(*STAFF))):
    a = await _staff_appt(appt_id, user)
    moved = await _move(a, body.slot_id, user["role"])
    patient = await db.users.find_one({"_id": ObjectId(a["patient_id"])}) if ObjectId.is_valid(a["patient_id"]) else None
    if patient:
        background.add_task(_notify, moved, patient, "moved")
    return sec_view(moved) if user["role"] == "secretary" else moved


async def _doctors_and_clinics(doc_ids: list[str]) -> tuple[dict, dict]:
    proj = {"_id": 0, "id": 1, "specialty": 1, "clinic_id": 1, "address": 1, "photo_url": 1}
    doctors = {d["id"]: d for d in await db.doctors.find({"id": {"$in": doc_ids}}, proj).to_list(500)}
    clinic_ids = [d["clinic_id"] for d in doctors.values() if d.get("clinic_id")]
    clinics = {c["id"]: c for c in await db.clinics.find({"id": {"$in": clinic_ids}}, {"_id": 0}).to_list(500)}
    return doctors, clinics


def _decorate_location(a: dict, d: dict, c: dict | None) -> None:
    a["specialty"] = d.get("specialty")
    a["photo_url"] = d.get("photo_url")
    a["clinic_name"] = c["name"] if c else None
    a["clinic_address"] = clinic_address(c) if c else d.get("address")
    a["clinic_phone"] = c.get("phone") if c else None
    a["clinic_street"] = d.get("address")
    a["clinic_district"] = (c or {}).get("quartier") or d.get("district")
    a["clinic_city"] = (c or {}).get("ville") or d.get("city")


def _decorate_rules(a: dict, now: datetime) -> None:
    starts = _starts_at(a)
    a["is_upcoming"] = a["status"] in ACTIVE_STATUS and (starts >= now or a["date"] == now.date().isoformat())
    a["cancel_block_reason"] = _cancel_block(a, starts, now)
    a["can_cancel"] = a["is_upcoming"] and a["cancel_block_reason"] is None
    a["move_block_reason"] = _move_block(a, starts, now)
    a["can_move"] = a["is_upcoming"] and a["move_block_reason"] is None


@router.get("/mine/rebook")
async def rebook(user: dict = Depends(require_roles("patient"))):
    """Médecins déjà consultés (3 au plus) et leur prochain créneau libre."""
    past = await db.appointments.find({"patient_id": str(user["_id"]), "status": {"$in": ["COMPLETED", "PAST", "ARRIVED"]}},
                                      {"_id": 0, "doctor_id": 1}).sort([("date", -1)]).to_list(200)
    ids = list(dict.fromkeys(a["doctor_id"] for a in past))[:3]
    now = datetime.now(timezone.utc)
    today, hm = now.strftime("%Y-%m-%d"), now.strftime("%H:%M")
    out = []
    for did in ids:
        d = await db.doctors.find_one({"id": did}, {"_id": 0, "id": 1, "name": 1, "specialty": 1})
        if not d:
            continue
        s = await db.slots.find_one({"doctor_id": did, "is_booked": False, "$or": [{"date": {"$gt": today}}, {"date": today, "start_time": {"$gt": hm}}]},
                                    {"_id": 0, "id": 1, "date": 1, "start_time": 1}, sort=[("date", 1), ("start_time", 1)])
        out.append({"doctor_id": did, "doctor_name": d.get("name"), "specialty": d.get("specialty"), "next_slot": s})
    return {"items": out}


@router.get("/mine")
async def my_appointments(scope: str | None = Query(None, pattern="^(upcoming|past)$"), skip: int = Query(0, ge=0),
                          limit: int = Query(200, ge=1, le=200), user: dict = Depends(get_current_user)):
    items = await db.appointments.find({"patient_id": str(user["_id"]), "status": {"$nin": list(HIDDEN_STATUS)}}, {"_id": 0}).sort([("date", -1), ("start_time", -1)]).to_list(1000)
    doctors, clinics = await _doctors_and_clinics(list({a["doctor_id"] for a in items}))
    now = datetime.now(timezone.utc)
    for a in items:
        d = doctors.get(a["doctor_id"], {})
        _decorate_location(a, d, clinics.get(d.get("clinic_id")))
        _decorate_rules(a, now)
    if scope == "upcoming":
        items = sorted((a for a in items if a["is_upcoming"]), key=lambda a: (a["date"], a["start_time"]))
    elif scope == "past":
        items = [a for a in items if not a["is_upcoming"]]
    total = len(items)
    return {"items": items[skip:skip + limit], "total": total, "has_more": skip + limit < total, "cancel_min_hours": CANCEL_MIN_HOURS}


ACTIVE_STATUS = ("PENDING", "CONFIRMED")
CANCEL_MIN_HOURS = 48


def _starts_at(a: dict) -> datetime:
    # Conakry = UTC+0 toute l'année
    return datetime.strptime(f"{a['date']} {a['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)


def _cancel_block(a: dict, starts: datetime, now: datetime) -> str | None:
    """Rendez-vous non payé : annulable à tout moment avant l'heure. Payé en ligne : voir refunds.py (désactivé)."""
    if a["status"] not in ACTIVE_STATUS or starts < now:
        return "Rendez-vous non annulable"
    if a.get("payment_status") == "PAID":
        return "Rendez-vous payé : vous pouvez le déplacer"
    return None


def _move_block(a: dict, starts: datetime, now: datetime) -> str | None:
    if a["status"] not in ACTIVE_STATUS or starts < now:
        return "Rendez-vous non modifiable"
    if starts - now < timedelta(hours=CANCEL_MIN_HOURS):
        return "Moins de 48 h : contactez le cabinet"
    return None


class RescheduleIn(BaseModel):
    slot_id: str


@router.post("/{appt_id}/reschedule")
async def reschedule(appt_id: str, body: RescheduleIn, background: BackgroundTasks, user: dict = Depends(require_roles("patient"))):
    a = await db.appointments.find_one({"id": appt_id, "patient_id": str(user["_id"])})
    if not a:
        raise HTTPException(404, "Rendez-vous introuvable")
    reason = _move_block(a, _starts_at(a), datetime.now(timezone.utc))
    if reason:
        raise HTTPException(400, reason)
    moved = await _move(a, body.slot_id, "patient")
    background.add_task(_notify, moved, user, "moved")
    return moved


async def _move(a: dict, slot_id: str, by: str) -> dict:
    now = datetime.now(timezone.utc)
    slot = await db.slots.find_one({"id": slot_id}, {"_id": 0})
    if not slot or slot["doctor_id"] != a["doctor_id"]:
        raise HTTPException(400, "Créneau invalide : choisissez un créneau du même médecin")
    if _starts_at(slot) <= now:
        raise HTTPException(400, "Ce créneau est déjà passé")
    res = await db.slots.update_one({"id": slot_id, "is_booked": False}, {"$set": {"is_booked": True}})
    if res.modified_count == 0:
        raise HTTPException(400, "Ce créneau n'est plus disponible")
    if a.get("slot_id"):
        await db.slots.update_one({"id": a["slot_id"]}, {"$set": {"is_booked": False}})
        slot_freed(a["slot_id"])
    history = {"from_date": a["date"], "from_time": a["start_time"], "at": now.isoformat(), "by": by}
    await db.appointments.update_one({"id": a["id"]}, {
        "$set": {"slot_id": slot["id"], "date": slot["date"], "start_time": slot["start_time"], "end_time": slot.get("end_time")},
        "$inc": {"reschedule_count": 1},
        "$push": {"reschedule_history": history},
        "$unset": {"reminder_sent_at": "", "reminder_status": "", "patient_late_min": "", "patient_late_at": ""},
    })
    return await db.appointments.find_one({"id": a["id"]}, {"_id": 0})


class CancelIn(BaseModel):
    reason: str = Field("", max_length=200)


@router.post("/{appt_id}/cancel")
async def cancel_appointment(appt_id: str, background: BackgroundTasks, body: CancelIn | None = None, user: dict = Depends(require_roles("patient"))):
    a = await db.appointments.find_one({"id": appt_id, "patient_id": str(user["_id"])})
    if not a:
        raise HTTPException(404, "Rendez-vous introuvable")
    if a.get("status") == "CANCELLED":
        return {"id": appt_id, "status": "CANCELLED"}
    reason = _cancel_block(a, _starts_at(a), datetime.now(timezone.utc))
    if reason:
        raise HTTPException(400, reason)
    await do_cancel(a, "patient", (body.reason.strip() if body else "") or None)
    background.add_task(cancelled_by_patient, a)
    return {"id": appt_id, "status": "CANCELLED"}


@router.get("/doctor")
async def doctor_appointments(
    doctor_id: str | None = None,
    date: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    user: dict = Depends(require_roles("doctor", "secretary", "admin")),
):
    query: dict = {"status": {"$nin": list(HIDDEN_STATUS)}}
    if user["role"] == "doctor":
        my = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1})
        query["doctor_id"] = my["id"] if my else "__none__"
    else:
        query.update(await scope_doctor_filter(user, doctor_id))
    await close_past({"doctor_id": query["doctor_id"]} if isinstance(query.get("doctor_id"), str) else None)
    if date:
        query["date"] = date
    elif from_date:
        query["date"] = {"$gte": from_date, **({"$lte": to_date} if to_date else {})}
    items = await db.appointments.find(query, {"_id": 0}).sort([("date", 1), ("start_time", 1)]).to_list(300)
    pids = list({ObjectId(a["patient_id"]) for a in items if ObjectId.is_valid(a.get("patient_id") or "")})
    emails = {str(u["_id"]): u.get("email") for u in await db.users.find({"_id": {"$in": pids}}, {"email": 1}).to_list(1000)}
    live = {(d.get("patient_id"), d.get("doctor_user_id")) async for d in db.consult_drafts.find(
        {"patient_id": {"$in": [a.get("patient_id") for a in items if a.get("status") in ("ARRIVED", "CONFIRMED", "PENDING")]}}, {"patient_id": 1, "doctor_user_id": 1})}
    for a in items:
        a["in_consultation"] = a.get("status") in ("ARRIVED", "CONFIRMED", "PENDING") and (a.get("patient_id"), a.get("doctor_user_id")) in live
        e = emails.get(a.get("patient_id")) or ""
        a["patient_has_email"] = bool(e) and not e.endswith((".local", "@sans-email.guidoc"))
    if user["role"] == "secretary":
        items = [sec_view(a) for a in items]
    return {"items": items}


def sec_view(a: dict | None) -> dict | None:
    return {k: v for k, v in a.items() if k in SEC_FIELDS} if a else a


# Liste fermée des champs envoyés au secrétariat : jamais de motif ni de contenu médical.
async def close_past(scope: dict | None = None) -> int:
    """Rendez-vous des jours passés jamais pointés : « Terminé » s'il y a eu une consultation, sinon « Non venu »."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    n = 0
    async for a in db.appointments.find({**(scope or {}), "date": {"$lt": today}, "status": {"$in": ["PENDING", "CONFIRMED"]}},
                                        {"_id": 0, "id": 1}):
        done = await db.consultations.find_one({"appointment_id": a["id"]}, {"_id": 1})
        await db.appointments.update_one({"id": a["id"]}, {"$set": {"status": "COMPLETED" if done else "NO_SHOW", "auto_closed": True}})
        n += 1
    return n


SEC_FIELDS = {"id", "patient_id", "patient_name", "patient_phone", "patient_birth_date", "doctor_id", "doctor_name", "date", "start_time", "end_time",
              "status", "type", "payment_status", "fee_gnf", "amount_gnf", "arrived_at", "completed_at", "created_at", "slot_id", "in_consultation",
              "patient_has_email", "notified_at", "admin_note", "booked_by", "source"}


@router.post("/{appt_id}/notify-doctor")
async def notify_doctor(appt_id: str, user: dict = Depends(require_roles(*STAFF))):
    """Prévenir le médecin qu'un patient attend : message interne + heure gardée sur le rendez-vous."""
    appt = await db.appointments.find_one({"id": appt_id}, {"_id": 0})
    if not appt or user["role"] == "admin":
        raise HTTPException(404, "Rendez-vous introuvable")
    await assert_cabinet(user, appt["doctor_id"])
    from routers.messages import send, MessageIn
    t = datetime.now(timezone.utc)
    await send(MessageIn(conv_id="cabinet", text=f"Patient en salle d'attente : {appt.get('patient_name')}."), user)
    await db.appointments.update_one({"id": appt_id}, {"$set": {"notified_at": t.isoformat()}})
    return {"notified_at": t.isoformat()}


class StatusIn(BaseModel):
    status: str


@router.patch("/{appt_id}/status")
async def update_status(appt_id: str, body: StatusIn, user: dict = Depends(require_roles("doctor", "secretary"))):
    if body.status not in APPT_STATUS:
        raise HTTPException(400, "Statut invalide")
    appt = await db.appointments.find_one({"id": appt_id})
    if not appt:
        raise HTTPException(404, "Rendez-vous introuvable")
    await assert_cabinet(user, appt["doctor_id"])
    if body.status == "ARRIVED" and await _clinic_doctor((await db.doctors.find_one({"id": appt["doctor_id"]}, {"_id": 0, "user_id": 1}) or {}).get("user_id")):
        raise HTTPException(403, "En clinique, l'arrivée s'enregistre dans le parcours clinique (Marquer arrivé, puis Envoyer à l'infirmier).")
    if body.status == "CANCELLED":
        if appt.get("status") != "CANCELLED":
            await do_cancel(appt, user["role"], None)
        return {"id": appt_id, "status": "CANCELLED"}
    await db.appointments.update_one({"id": appt_id}, {"$set": {"status": body.status,
                                     **({"arrived_at": datetime.now(timezone.utc).isoformat()} if body.status == "ARRIVED" else {})}})
    return {"id": appt_id, "status": body.status}


def _pct(curr: float, prev: float) -> float:
    if prev > 0:
        return round((curr - prev) / prev * 100, 1)
    return 100.0 if curr > 0 else 0.0


def _date_keys(start: int, stop: int) -> list[str]:
    today = datetime.now(timezone.utc).date()
    return [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(start, stop, -1)]


async def _stats_doctor_id(user: dict, doctor_id: str | None) -> str | None:
    if user["role"] != "doctor":
        return doctor_id
    my = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1})
    return my["id"] if my else None


def _revenue_by_day(invoices: list[dict], date_keys: list[str]) -> tuple[dict, dict]:
    rev_by_day = {d: 0 for d in date_keys}
    by_method = {"CASH": 0, "ORANGE_MONEY": 0, "MTN_MOMO": 0, "CARD": 0}
    for inv in invoices:
        if inv.get("date") in rev_by_day:
            rev_by_day[inv["date"]] += inv["amount_gnf"]
        by_method[inv["method"]] = by_method.get(inv["method"], 0) + inv["amount_gnf"]
    return rev_by_day, by_method


def _appts_by_day(appts: list[dict], date_keys: list[str]) -> dict:
    out = {d: 0 for d in date_keys}
    for a in appts:
        if a.get("date") in out:
            out[a["date"]] += 1
    return out


@router.get("/stats")
async def doctor_stats(doctor_id: str | None = None, days: int = 7, user: dict = Depends(require_roles("doctor", "admin"))):
    days = days if days in (7, 30, 90) else 7
    did = await _stats_doctor_id(user, doctor_id)
    scope = {"doctor_id": did} if did else {}
    invoices = await db.invoices.find({"status": "SUCCESSFUL", **scope}, {"_id": 0, "amount_gnf": 1, "method": 1, "date": 1}).to_list(5000)
    appts = await db.appointments.find(scope, {"_id": 0, "date": 1, "status": 1}).to_list(5000)
    date_keys = _date_keys(days - 1, -1)
    prev_keys = set(_date_keys(2 * days - 1, days - 1))
    rev_by_day, by_method = _revenue_by_day(invoices, date_keys)
    appt_by_day = _appts_by_day(appts, date_keys)
    rev_prev = sum(inv["amount_gnf"] for inv in invoices if inv.get("date") in prev_keys)
    appt_prev = sum(1 for a in appts if a.get("date") in prev_keys)
    rev_curr = sum(rev_by_day.values())
    appt_curr = sum(appt_by_day.values())
    done = [a for a in appts if a.get("status") == "COMPLETED"]
    cons_by_day = _appts_by_day(done, date_keys)
    cons_curr = sum(cons_by_day.values())
    cons_prev = sum(1 for a in done if a.get("date") in prev_keys)
    in_period = [a for a in appts if a.get("date") in cons_by_day and a.get("status") not in ("CANCELLED", "RESCHEDULED")]
    missed = sum(1 for a in in_period if a.get("status") == "NO_SHOW")
    sched = ((await db.doctors.find_one({"id": did}, {"_id": 0, "schedule": 1})) or {}).get("schedule") if did else None

    def closed(d: str) -> bool:
        if not sched:
            return False
        return d in sched.get("closed_dates", []) or not sched.get("days", {}).get(str(datetime.strptime(d, "%Y-%m-%d").weekday()))
    from routers.clinic_mode import is_clinic_doctor
    out = {
        "consultations_by_day": [{"date": d, "n": cons_by_day[d], "closed": closed(d) and not cons_by_day[d]} for d in date_keys],
        "total_consultations": cons_curr,
        "consultations_change_pct": _pct(cons_curr, cons_prev),
        "missed": missed,
        "missed_pct": round(100 * missed / len(in_period)) if in_period else 0,
        "revenue_by_day": [{"date": d[5:], "montant": rev_by_day[d]} for d in date_keys],
        "appointments_by_day": [{"date": d[5:], "rdv": appt_by_day[d]} for d in date_keys],
        "revenue_by_method": by_method,
        "total_revenue": rev_curr,
        "total_appointments": appt_curr,
        "revenue_prev_period": rev_prev,
        "revenue_change_pct": _pct(rev_curr, rev_prev),
        "appointments_prev_period": appt_prev,
        "appointments_change_pct": _pct(appt_curr, appt_prev),
        "period_days": days,
    }
    if user.get("role") == "doctor" and await is_clinic_doctor(str(user["_id"])):
        for k in ("revenue_by_day", "revenue_by_method", "total_revenue", "revenue_prev_period", "revenue_change_pct"):
            out.pop(k)
    return out


async def _email_reminder(a: dict) -> str:
    from mailer import deliver, user_by_id
    from patient_notify import title_name
    from settings_store import usage_enabled
    if not await usage_enabled("reminder", a.get("doctor_id")):
        return "disabled"
    p = await user_by_id(a.get("patient_id"))
    mode = "en vidéo" if a.get("mode") == "VIDEO" else "au cabinet"
    status = await deliver(p, "reminder", "Rappel de votre rendez-vous", [
        f"Bonjour {title_name((p or {}).get('name', ''))},",
        f"Rappel : rendez-vous le {a['date'][8:10]}/{a['date'][5:7]}/{a['date'][:4]} à {int(a['start_time'][:2])} h {a['start_time'][3:5]} avec {title_name(a.get('doctor_name', ''))} ({mode}).",
        "En cas d'empêchement, prévenez le cabinet."], link="/patient", link_label="Voir mon rendez-vous")
    await db.appointments.update_one({"id": a["id"]}, {"$set": {
        "reminder_sent_at": datetime.now(timezone.utc).isoformat(), "reminder_status": status}})
    return status


@router.post("/{appt_id}/remind")
async def remind(appt_id: str, user: dict = Depends(require_roles("doctor", "secretary"))):
    a = await db.appointments.find_one({"id": appt_id})
    if not a:
        raise HTTPException(404, "Rendez-vous introuvable")
    await assert_cabinet(user, a["doctor_id"])
    status = await _email_reminder(a)
    if status == "skipped":
        raise HTTPException(400, "Pas d'adresse e-mail pour ce patient")
    if status == "disabled":
        raise HTTPException(409, "Les rappels sont désactivés par l'administrateur")
    return {"appt_id": appt_id, "status": status}


async def send_due_reminders() -> int:
    """Envoie par SMS les rappels pour les RDV confirmés du lendemain (non encore rappelés)."""
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).strftime("%Y-%m-%d")
    appts = await db.appointments.find(
        {"date": tomorrow, "status": "CONFIRMED", "reminder_sent_at": {"$exists": False}}
    ).to_list(1000)
    sent = 0
    for a in appts:
        if await _email_reminder(a) == "sent":
            sent += 1
    return sent
