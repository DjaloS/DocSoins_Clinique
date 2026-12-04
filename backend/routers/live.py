"""Jour du rendez-vous : patients avant vous, retard annoncé par le cabinet, « j'aurai du retard »."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from auth import require_roles
from cabinet import assert_cabinet
from database import db
from mailer import deliver, user_by_id
from patient_notify import title_name

router = APIRouter(prefix="/api/live", tags=["live"])
OPEN = ("PENDING", "CONFIRMED", "ARRIVED", "IN_PROGRESS")
IN_ROOM = ("ARRIVED", "IN_PROGRESS")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def hfr(t: str) -> str:
    return f"{int(t[:2])} h {t[3:5]}"


def _at(date: str, hm: str) -> datetime:
    return datetime.strptime(f"{date} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)


async def _delay(doctor_id: str) -> int:
    d = await db.cabinet_delays.find_one({"doctor_id": doctor_id, "date": _now().date().isoformat()}, {"_id": 0, "minutes": 1})
    return (d or {}).get("minutes", 0)


async def _staff(doctor_id: str) -> list[dict]:
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "user_id": 1, "clinic_id": 1})
    users = [await user_by_id((d or {}).get("user_id"))]
    if d and d.get("clinic_id"):
        users += await db.users.find({"role": "secretary", "clinic_id": d["clinic_id"]}).to_list(20)
    return [u for u in users if u]


def _estimate(a: dict, ahead: int, delay: int, now: datetime) -> str:
    dur = 20
    if a.get("end_time"):
        dur = max(10, int((_at(a["date"], a["end_time"]) - _at(a["date"], a["start_time"])).total_seconds() // 60))
    est = max(_at(a["date"], a["start_time"]) + timedelta(minutes=delay), now + timedelta(minutes=ahead * dur))
    est += timedelta(minutes=(-est.minute) % 5)
    return _hm(est)


async def _doctor_id_for(user: dict, doctor_id: str | None) -> str:
    if user["role"] == "doctor":
        d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1})
        if not d:
            raise HTTPException(404, "Profil médecin introuvable")
        return d["id"]
    if not doctor_id:
        raise HTTPException(400, "Choisissez le médecin")
    await assert_cabinet(user, doctor_id)
    return doctor_id


@router.get("/appointment/{appt_id}")
async def live_for_patient(appt_id: str, user: dict = Depends(require_roles("patient"))):
    a = await db.appointments.find_one({"id": appt_id, "patient_id": str(user["_id"])}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Rendez-vous introuvable")
    now = _now()
    if a["date"] != now.date().isoformat() or a["status"] not in OPEN:
        return {"live": False}
    day = await db.appointments.find({"doctor_id": a["doctor_id"], "date": a["date"], "status": {"$in": list(OPEN)}, "id": {"$ne": a["id"]}},
                                     {"_id": 0, "start_time": 1, "status": 1, "type": 1}).to_list(300)
    # Seulement un nombre : jamais de nom d'autre patient.
    ahead = sum(1 for x in day if (x.get("type") == "WALK_IN" and x["status"] in IN_ROOM)
                or (x.get("type") != "WALK_IN" and x["start_time"] < a["start_time"]))
    delay = await _delay(a["doctor_id"])
    return {"live": True, "ahead": ahead, "estimate": _estimate(a, ahead, delay, now), "delay_min": delay,
            "updated_at": _hm(now), "my_late_min": a.get("patient_late_min") or 0}


class LateIn(BaseModel):
    minutes: int


@router.post("/appointment/{appt_id}/late")
async def patient_late(appt_id: str, body: LateIn, background: BackgroundTasks, user: dict = Depends(require_roles("patient"))):
    if body.minutes not in (10, 20, 30):
        raise HTTPException(400, "Choisissez 10, 20 ou 30 minutes")
    a = await db.appointments.find_one({"id": appt_id, "patient_id": str(user["_id"])}, {"_id": 0})
    if not a or a["date"] != _now().date().isoformat() or a["status"] not in ("PENDING", "CONFIRMED"):
        raise HTTPException(400, "Possible seulement le jour du rendez-vous, avant votre arrivée")
    await db.appointments.update_one({"id": appt_id}, {"$set": {"patient_late_min": body.minutes, "patient_late_at": _now().isoformat()}})
    line = f"{title_name(a['patient_name'])} prévient : en retard de {body.minutes} min pour le rendez-vous de {hfr(a['start_time'])}."
    for u in await _staff(a["doctor_id"]):
        background.add_task(deliver, u, "appointment", "Patient en retard", [line])
    return {"my_late_min": body.minutes}


@router.get("/cabinet")
async def cabinet_state(doctor_id: str | None = None, user: dict = Depends(require_roles("doctor", "secretary"))):
    did = await _doctor_id_for(user, doctor_id)
    waiting = await db.waitlist.count_documents({"doctor_id": did, "active": True, "$or": [{"before": {"$exists": False}}, {"before": {"$gt": _now().isoformat()}}]})
    return {"doctor_id": did, "delay_min": await _delay(did), "waitlist": waiting}


class DelayIn(BaseModel):
    minutes: int
    doctor_id: str | None = None


async def _announce(did: str, minutes: int) -> None:
    doc = await db.doctors.find_one({"id": did}, {"_id": 0, "name": 1})
    name = title_name((doc or {}).get("name") or "votre médecin")
    name = name if name.startswith("Dr") else f"Dr {name}"
    today = _now().date().isoformat()
    seen = set()
    for a in await db.appointments.find({"doctor_id": did, "date": today, "status": {"$in": ["PENDING", "CONFIRMED"]}, "type": {"$ne": "WALK_IN"}},
                                        {"_id": 0}).sort("start_time", 1).to_list(300):
        if a.get("patient_id") in seen:
            continue
        seen.add(a.get("patient_id"))
        est = _hm(_at(today, a["start_time"]) + timedelta(minutes=minutes))
        await deliver(await user_by_id(a.get("patient_id")), "appointment", "Retard annoncé par le cabinet",
                      [f"Le cabinet du {name} annonce un retard de {minutes} min. Votre passage est estimé vers {hfr(est)}."])


@router.post("/cabinet/delay")
async def announce_delay(body: DelayIn, background: BackgroundTasks, user: dict = Depends(require_roles("doctor", "secretary"))):
    if body.minutes not in (0, 10, 15, 30, 45, 60):
        raise HTTPException(400, "Choisissez 10, 15, 30, 45 ou 60 minutes")
    did = await _doctor_id_for(user, body.doctor_id)
    today = _now().date().isoformat()
    prev = await _delay(did)
    await db.cabinet_delays.update_one({"doctor_id": did, "date": today},
                                       {"$set": {"minutes": body.minutes, "at": _now().isoformat(), "by": user["role"]}}, upsert=True)
    if body.minutes and body.minutes != prev:
        background.add_task(_announce, did, body.minutes)
    return {"doctor_id": did, "delay_min": body.minutes}
