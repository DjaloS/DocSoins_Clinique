"""Fermeture exceptionnelle : le patient choisit un nouveau créneau via un lien personnel (aucune information médicale)."""
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api/rebook", tags=["rebook"])


async def issue_token(appt: dict) -> str:
    tok = appt.get("closure_token") or secrets.token_urlsafe(9)
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"closure_token": tok}})
    return tok


async def _appt(token: str) -> dict:
    a = await db.appointments.find_one({"closure_token": token, "status": {"$in": ["PENDING", "CONFIRMED"]}}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Ce lien n'est plus valable")
    return a


async def _free(a: dict) -> list[dict]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return await db.slots.find({"doctor_id": a["doctor_id"], "is_booked": False, "date": {"$gt": max(a["date"], today)}},
                               {"_id": 0, "id": 1, "date": 1, "start_time": 1}).sort([("date", 1), ("start_time", 1)]).limit(3).to_list(3)


@router.get("/{token}")
async def rebook_view(token: str):
    a = await _appt(token)
    d = await db.doctors.find_one({"id": a["doctor_id"]}, {"_id": 0, "name": 1, "specialty": 1, "city": 1, "district": 1}) or {}
    return {"date": a["date"], "start_time": a["start_time"], "doctor": d, "doctor_id": a["doctor_id"], "slots": await _free(a)}


class PickIn(BaseModel):
    slot_id: str


@router.post("/{token}")
async def rebook_pick(token: str, body: PickIn):
    a = await _appt(token)
    s = await db.slots.find_one_and_update({"id": body.slot_id, "doctor_id": a["doctor_id"], "is_booked": False}, {"$set": {"is_booked": True}})
    if not s:
        raise HTTPException(409, "Ce créneau n'est plus libre")
    if a.get("slot_id"):
        await db.slots.update_one({"id": a["slot_id"]}, {"$set": {"is_booked": False}})
    await db.appointments.update_one({"id": a["id"]}, {"$set": {"slot_id": s["id"], "date": s["date"], "start_time": s["start_time"], "end_time": s["end_time"],
                                                               "status": "CONFIRMED", "rebooked_at": datetime.now(timezone.utc).isoformat()},
                                                      "$unset": {"closure_token": "", "closure_notified_at": ""}})
    return {"date": s["date"], "start_time": s["start_time"]}
