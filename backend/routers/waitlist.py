"""Liste d'attente : quand un créneau plus tôt se libère, les inscrits sont prévenus par ordre d'inscription ; le premier qui clique l'obtient."""
import os
import uuid
import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from mailer import deliver, user_by_id

router = APIRouter(prefix="/api/waitlist", tags=["waitlist"])
logger = logging.getLogger(__name__)
MAX_PER_SLOT = 8
TAKEN = "Ce créneau a déjà été pris"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _start(date: str, hm: str) -> str:
    return datetime.strptime(f"{date} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).isoformat()


def _hfr(t: str) -> str:
    return f"{int(t[:2])} h {t[3:5]}"


class WaitlistIn(BaseModel):
    doctor_id: str
    appointment_id: str | None = None
    preferred_dates: list[str] = Field(default_factory=list, max_length=14)


@router.post("")
async def join(body: WaitlistIn, user: dict = Depends(require_roles("patient"))):
    pid = str(user["_id"])
    appt = None
    if body.appointment_id:
        appt = await db.appointments.find_one({"id": body.appointment_id, "patient_id": pid, "doctor_id": body.doctor_id,
                                               "status": {"$in": ["PENDING", "CONFIRMED"]}}, {"_id": 0})
        if not appt:
            raise HTTPException(404, "Rendez-vous introuvable")
    q = {"id": body.doctor_id} if appt else {"id": body.doctor_id, "is_verified_by_admin": True, "is_demo": {"$ne": True}}
    d = await db.doctors.find_one(q, {"_id": 0, "name": 1})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    if await db.waitlist.find_one({"doctor_id": body.doctor_id, "patient_id": pid, "active": True}):
        raise HTTPException(400, "Vous êtes déjà sur la liste d'attente de ce médecin")
    doc = {"id": str(uuid.uuid4()), "doctor_id": body.doctor_id, "doctor_name": d["name"], "patient_id": pid,
           "patient_name": user["name"], "preferred_dates": sorted(set(body.preferred_dates)), "active": True, "created_at": _now()}
    if appt:
        doc.update(appointment_id=appt["id"], before=_start(appt["date"], appt["start_time"]))
    await db.waitlist.insert_one(dict(doc))
    return doc


@router.get("/mine")
async def mine(user: dict = Depends(require_roles("patient"))):
    pid = str(user["_id"])
    # L'inscription s'arrête toute seule après le rendez-vous.
    await db.waitlist.update_many({"patient_id": pid, "active": True, "before": {"$lte": _now()}}, {"$set": {"active": False, "expired_at": _now()}})
    items = await db.waitlist.find({"patient_id": pid, "active": True}, {"_id": 0}).to_list(100)
    return {"items": items}


@router.delete("/{entry_id}")
async def leave(entry_id: str, user: dict = Depends(require_roles("patient"))):
    res = await db.waitlist.update_one({"id": entry_id, "patient_id": str(user["_id"])}, {"$set": {"active": False}})
    if res.matched_count == 0:
        raise HTTPException(404, "Inscription introuvable")
    return {"id": entry_id, "active": False}


async def close_entry(doctor_id: str, patient_id: str):
    await db.waitlist.update_many({"doctor_id": doctor_id, "patient_id": patient_id, "active": True},
                                  {"$set": {"active": False, "fulfilled_at": _now()}})


@router.get("/offer/{slot_id}")
async def offer(slot_id: str, w: str, user: dict = Depends(require_roles("patient"))):
    e = await db.waitlist.find_one({"id": w, "patient_id": str(user["_id"])}, {"_id": 0})
    slot = await db.slots.find_one({"id": slot_id}, {"_id": 0})
    if not e or not slot or slot["doctor_id"] != e["doctor_id"]:
        raise HTTPException(404, "Proposition introuvable")
    taken = slot["is_booked"] or _start(slot["date"], slot["start_time"]) <= _now()
    return {"doctor_name": e["doctor_name"], "date": slot["date"], "start_time": slot["start_time"], "taken": taken, "active": e["active"]}


class ClaimIn(BaseModel):
    slot_id: str
    entry_id: str


@router.post("/claim")
async def claim(body: ClaimIn, user: dict = Depends(require_roles("patient"))):
    from routers.appointments import _move
    from patient_notify import sms_moved
    e = await db.waitlist.find_one_and_update({"id": body.entry_id, "patient_id": str(user["_id"]), "active": True},
                                              {"$set": {"active": False, "fulfilled_at": _now()}}, projection={"_id": 0})
    if not e or not e.get("appointment_id"):
        raise HTTPException(404, "Inscription introuvable ou terminée")
    reopen = {"$set": {"active": True}, "$unset": {"fulfilled_at": ""}}
    a = await db.appointments.find_one({"id": e["appointment_id"], "status": {"$in": ["PENDING", "CONFIRMED"]}})
    slot = await db.slots.find_one({"id": body.slot_id}, {"_id": 0})
    if not a or not slot:
        raise HTTPException(404, "Rendez-vous introuvable")
    if _start(slot["date"], slot["start_time"]) >= e["before"]:
        await db.waitlist.update_one({"id": e["id"]}, reopen)
        raise HTTPException(400, "Ce créneau n'est pas plus tôt que votre rendez-vous")
    try:
        moved = await _move(a, body.slot_id, "waitlist")
    except HTTPException as exc:
        await db.waitlist.update_one({"id": e["id"]}, reopen)
        raise HTTPException(409, TAKEN) from exc
    asyncio.create_task(_safe_call(sms_moved, moved))
    return moved


async def _broadcast(slot_id: str):
    slot = await db.slots.find_one({"id": slot_id, "is_booked": False}, {"_id": 0})
    if not slot:
        return
    start = _start(slot["date"], slot["start_time"])
    if start <= _now():
        return
    entries = await db.waitlist.find({"doctor_id": slot["doctor_id"], "active": True}, {"_id": 0}).sort("created_at", 1).to_list(200)
    entries = [e for e in entries if (e.get("before") or "9999") > start and (not e["preferred_dates"] or slot["date"] in e["preferred_dates"])][:MAX_PER_SLOT]
    base = os.environ["FRONTEND_URL"].rstrip("/")
    for e in entries:
        d, m, y = slot["date"][8:], slot["date"][5:7], slot["date"][:4]
        await deliver(await user_by_id(e["patient_id"]), "waitlist", "Un créneau plus tôt s'est libéré",
                      [f"Un créneau s'est libéré chez {e['doctor_name']} le {d}/{m}/{y} à {_hfr(slot['start_time'])}.",
                       "Le premier qui le prend l'obtient. Votre rendez-vous actuel sera alors libéré."],
                      link=f"{base}/patient?tab=creneau&slot={slot['id']}&w={e['id']}", link_label="Prendre ce créneau")
    await db.slots.update_one({"id": slot_id}, {"$set": {"waitlist_notified": len(entries)}})


def slot_freed(slot_id: str | None):
    """À appeler dès qu'un créneau redevient libre (annulation, déplacement)."""
    if slot_id:
        asyncio.create_task(_safe_call(_broadcast, slot_id))


async def _safe_call(fn, *args):
    try:
        await fn(*args)
    except Exception as e:
        logger.error(f"Liste d'attente : échec ({e})")
