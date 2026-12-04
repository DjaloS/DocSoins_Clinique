"""Horaires des médecins : jours, plages, durée, dates fermées → génération des créneaux."""
import re
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from database import db
from auth import require_roles
from cabinet import assert_cabinet, assert_active_doctor

router = APIRouter(prefix="/api/schedules", tags=["schedules"])

HORIZON_DAYS = 28
DURATIONS = (15, 20, 30, 45, 60)
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULT = {"duration": 30, "closed_dates": [],
           "days": {str(i): ([["09:00", "16:00"]] if i < 6 else []) for i in range(7)}}


class ScheduleIn(BaseModel):
    duration: int
    days: dict[str, list[list[str]]]
    closed_dates: list[str] = []
    closure_notes: dict[str, str] = {}


def _mins(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _validate_range(r: list[str]) -> None:
    if len(r) != 2 or not all(TIME_RE.match(t) for t in r) or _mins(r[0]) >= _mins(r[1]):
        raise HTTPException(400, f"Plage horaire invalide : {' - '.join(r)}")


def _validate_day(ranges: list[list[str]]) -> list[list[str]]:
    if len(ranges) > 4:
        raise HTTPException(400, "Quatre plages horaires maximum par jour")
    for r in ranges:
        _validate_range(r)
    clean = sorted(ranges, key=lambda r: _mins(r[0]))
    if any(_mins(a[1]) > _mins(b[0]) for a, b in zip(clean, clean[1:])):
        raise HTTPException(400, "Deux plages d'un même jour se chevauchent")
    return clean


def _validate(body: ScheduleIn) -> dict:
    if body.duration not in DURATIONS:
        raise HTTPException(400, "Durée de consultation invalide")
    if not all(DATE_RE.match(d) for d in body.closed_dates):
        raise HTTPException(400, "Date fermée invalide")
    days = {str(i): _validate_day(body.days.get(str(i), [])) for i in range(7)}
    closed = sorted(set(body.closed_dates))
    notes = {d: (body.closure_notes.get(d) or "").strip()[:120] for d in closed if (body.closure_notes.get(d) or "").strip()}
    return {"duration": body.duration, "days": days, "closed_dates": closed, "closure_notes": notes}


def _fits(schedule: dict, date: str, start: str) -> bool:
    if date in schedule["closed_dates"]:
        return False
    wd = str(datetime.strptime(date, "%Y-%m-%d").weekday())
    m = _mins(start)
    return any(_mins(a) <= m and m + schedule["duration"] <= _mins(b) for a, b in schedule["days"].get(wd, []))


async def _day_slots(doctor_id: str, schedule: dict, day, now: datetime) -> list[dict]:
    date = day.strftime("%Y-%m-%d")
    if date in schedule["closed_dates"]:
        return []
    booked = await db.slots.find({"doctor_id": doctor_id, "date": date, "is_booked": True}, {"_id": 0}).to_list(200)
    busy = [(_mins(s["start_time"]), _mins(s.get("end_time") or s["start_time"]) or _mins(s["start_time"]) + 30) for s in booked]
    out, dur = [], schedule["duration"]
    for a, b in schedule["days"].get(str(day.weekday()), []):
        m = _mins(a)
        while m + dur <= _mins(b):
            start_dt = datetime.strptime(f"{date} {_hhmm(m)}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            if start_dt > now and not any(m < e and m + dur > s for s, e in busy):
                out.append({"id": str(uuid.uuid4()), "doctor_id": doctor_id, "date": date, "start_time": _hhmm(m),
                            "end_time": _hhmm(m + dur), "is_booked": False})
            m += dur
    return out


async def regenerate(doctor_id: str, schedule: dict) -> int:
    now = datetime.now(timezone.utc)
    today = now.date()
    await db.slots.delete_many({"doctor_id": doctor_id, "is_booked": False, "date": {"$gte": today.strftime("%Y-%m-%d")}})
    slots = []
    for i in range(HORIZON_DAYS):
        slots += await _day_slots(doctor_id, schedule, today + timedelta(days=i), now)
    if slots:
        await db.slots.insert_many(slots)
    return len(slots)


async def ensure_day_slots(doctor_id: str, date: str) -> None:
    """Contrôle au-delà de la fenêtre de 28 jours : génère les créneaux du jour demandé depuis les horaires."""
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "schedule": 1})
    if not d or not d.get("schedule") or await db.slots.find_one({"doctor_id": doctor_id, "date": date}, {"_id": 1}):
        return
    slots = await _day_slots(doctor_id, d["schedule"], datetime.strptime(date, "%Y-%m-%d").date(), datetime.now(timezone.utc))
    if slots:
        await db.slots.insert_many(slots)


async def extend_all() -> int:
    """Cron quotidien : complète chaque jour manquant de la fenêtre de créneaux des médecins ayant des horaires."""
    now = datetime.now(timezone.utc)
    days = [now.date() + timedelta(days=i) for i in range(HORIZON_DAYS)]
    n = 0
    async for d in db.doctors.find({"schedule": {"$exists": True}, "status": {"$nin": ["PENDING", "REJECTED", "SUSPENDED"]}}, {"_id": 0, "id": 1, "schedule": 1}):
        have = set(await db.slots.distinct("date", {"doctor_id": d["id"], "date": {"$gte": days[0].isoformat()}}))
        for day in days:
            if day.isoformat() in have:
                continue
            slots = await _day_slots(d["id"], d["schedule"], day, now)
            if slots:
                await db.slots.insert_many(slots)
                n += len(slots)
    return n


async def _conflicts(doctor_id: str, schedule: dict) -> list[dict]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    appts = await db.appointments.find({"doctor_id": doctor_id, "date": {"$gte": today}, "status": {"$in": ["PENDING", "CONFIRMED"]}},
                                       {"_id": 0, "id": 1, "date": 1, "start_time": 1, "patient_name": 1, "payment_status": 1}
                                       ).sort([("date", 1), ("start_time", 1)]).to_list(500)
    return [a for a in appts if not _fits(schedule, a["date"], a["start_time"])]


async def _load(doctor_id: str, user: dict) -> dict:
    await assert_cabinet(user, doctor_id)
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "schedule": 1})
    if d is None:
        raise HTTPException(404, "Médecin introuvable")
    return d.get("schedule") or DEFAULT


@router.get("/{doctor_id}")
async def get_schedule(doctor_id: str, user: dict = Depends(require_roles("doctor", "secretary", "admin"))):
    schedule = await _load(doctor_id, user)
    return {"schedule": schedule, "conflicts": await _conflicts(doctor_id, schedule), "durations": DURATIONS}


@router.put("/{doctor_id}")
async def save_schedule(doctor_id: str, body: ScheduleIn, user: dict = Depends(require_roles("doctor", "secretary", "admin"))):
    await assert_active_doctor(user)
    await _load(doctor_id, user)
    schedule = _validate(body)
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"schedule": schedule,
                                                            "schedule_updated_at": datetime.now(timezone.utc).isoformat()}})
    count = await regenerate(doctor_id, schedule)
    return {"schedule": schedule, "slots_generated": count, "conflicts": await _conflicts(doctor_id, schedule)}


LIVE = ["PENDING", "CONFIRMED"]


@router.get("/{doctor_id}/closures")
async def closure_counts(doctor_id: str, dates: str = "", user: dict = Depends(require_roles("doctor", "secretary", "admin"))):
    """Nombre de rendez-vous à déplacer pour chaque date de fermeture."""
    await _load(doctor_id, user)
    ds = [d for d in dates.split(",") if DATE_RE.match(d)][:60]
    out = {}
    for d in ds:
        appts = await db.appointments.find({"doctor_id": doctor_id, "date": d, "status": {"$in": LIVE}}, {"_id": 0, "closure_notified_at": 1}).to_list(200)
        out[d] = {"count": len(appts), "notified": sum(1 for a in appts if a.get("closure_notified_at"))}
    return out


@router.post("/{doctor_id}/closures/{date}/notify")
async def closure_notify(doctor_id: str, date: str, user: dict = Depends(require_roles("doctor", "secretary"))):
    if not DATE_RE.match(date):
        raise HTTPException(400, "Date invalide")
    await _load(doctor_id, user)
    from patient_notify import closure_notice
    now = datetime.now(timezone.utc).isoformat()
    n = 0
    async for a in db.appointments.find({"doctor_id": doctor_id, "date": date, "status": {"$in": LIVE}}, {"_id": 0}):
        await closure_notice(a)
        await db.appointments.update_one({"id": a["id"]}, {"$set": {"closure_notified_at": now}})
        n += 1
    return {"notified": n}


@router.get("/{doctor_id}/week")
async def week(doctor_id: str, start: str, user: dict = Depends(require_roles("doctor", "secretary", "admin"))):
    """Vue semaine : créneaux libres / pris (avec RDV) / jours fermés, du lundi au dimanche."""
    if not DATE_RE.match(start):
        raise HTTPException(400, "Date de début invalide")
    schedule = await _load(doctor_id, user)
    monday = datetime.strptime(start, "%Y-%m-%d").date()
    monday -= timedelta(days=monday.weekday())
    dates = [(monday + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    slots = await db.slots.find({"doctor_id": doctor_id, "date": {"$in": dates}}, {"_id": 0}).sort("start_time", 1).to_list(2000)
    appts = await db.appointments.find({"doctor_id": doctor_id, "date": {"$in": dates}, "status": {"$in": ["PENDING", "CONFIRMED", "ARRIVED", "COMPLETED", *(["NO_SHOW", "IN_PROGRESS"] if user["role"] == "secretary" else [])]}},
                                       {"_id": 0}).to_list(1000)
    by_slot = {a.get("slot_id"): a for a in appts}
    by_time = {(a["date"], a["start_time"]): a for a in appts}
    now = datetime.now(timezone.utc)
    days = []
    for i, date in enumerate(dates):
        closed_reason = "Date fermée" if date in schedule["closed_dates"] else (None if schedule["days"].get(str(i)) else "Fermé")
        items = []
        used = set()
        for s in (x for x in slots if x["date"] == date):
            a = (by_slot.get(s["id"]) if s["is_booked"] else None) or by_time.get((date, s["start_time"]))
            past = datetime.strptime(f"{date} {s['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) <= now
            if a:
                used.add(a["id"])
            if user["role"] == "secretary":
                from routers.appointments import sec_view
                a = sec_view(a)
            items.append({"slot": s, "state": "booked" if s["is_booked"] or a else ("past" if past else "free"), "appointment": a})
        extra = [a for a in appts if a["date"] == date and a["id"] not in used]
        if user["role"] == "secretary":
            from routers.appointments import sec_view
            extra = [sec_view(a) for a in extra]
        days.append({"date": date, "weekday": i, "closed_reason": closed_reason, "items": items, "extra": extra})
    return {"start": dates[0], "end": dates[-1], "duration": schedule["duration"], "days": days}
