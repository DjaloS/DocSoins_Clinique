"""Avis certifiés : uniquement après une consultation terminée, un avis par consultation."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_roles
from database import db

router = APIRouter(prefix="/api/reviews", tags=["reviews"])
admin_router = APIRouter(prefix="/api/admin/reviews", tags=["admin-reviews"])
PUBLIC = {"_id": 0, "patient_id": 0}


class ReviewIn(BaseModel):
    appointment_id: str
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=600)


class ReplyIn(BaseModel):
    reply: str = Field(min_length=2, max_length=600)


class HideIn(BaseModel):
    hidden: bool


async def refresh_doctor_rating(doctor_id: str) -> None:
    agg = await db.reviews.aggregate([
        {"$match": {"doctor_id": doctor_id, "hidden": {"$ne": True}}},
        {"$group": {"_id": None, "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}},
    ]).to_list(1)
    avg, n = (round(agg[0]["avg"], 1), agg[0]["n"]) if agg else (None, 0)
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"rating_avg": avg, "review_count": n}})


def _short_name(name: str) -> str:
    parts = (name or "Patient").split()
    return parts[0] + (f" {parts[-1][0]}." if len(parts) > 1 else "")


@router.post("")
async def create_review(body: ReviewIn, user: dict = Depends(require_roles("patient"))):
    appt = await db.appointments.find_one({"id": body.appointment_id, "patient_id": str(user["_id"])}, {"_id": 0})
    if not appt:
        raise HTTPException(404, "Consultation introuvable")
    if appt["status"] != "COMPLETED":
        raise HTTPException(403, "Seule une consultation terminée peut recevoir un avis")
    review = {"id": str(uuid.uuid4()), "appointment_id": appt["id"], "doctor_id": appt["doctor_id"],
              "patient_id": str(user["_id"]), "patient_name": _short_name(user.get("name")), "rating": body.rating,
              "comment": body.comment.strip(), "reply": None, "hidden": False, "created_at": datetime.now(timezone.utc).isoformat()}
    res = await db.reviews.update_one({"appointment_id": appt["id"]}, {"$setOnInsert": review}, upsert=True)
    if not res.upserted_id:
        raise HTTPException(409, "Vous avez déjà laissé un avis pour cette consultation")
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"reviewed": True}})
    await refresh_doctor_rating(appt["doctor_id"])
    return {k: v for k, v in review.items() if k != "patient_id"}


@router.get("/doctor/{doctor_id}")
async def doctor_reviews(doctor_id: str):
    items = await db.reviews.find({"doctor_id": doctor_id, "hidden": {"$ne": True}}, PUBLIC).sort("created_at", -1).to_list(30)
    return {"items": items}


@router.get("/mine-as-doctor")
async def my_doctor_reviews(user: dict = Depends(require_roles("doctor"))):
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"id": 1})
    if not d:
        return {"items": []}
    return {"items": await db.reviews.find({"doctor_id": d["id"]}, PUBLIC).sort("created_at", -1).to_list(100)}


@router.post("/{review_id}/reply")
async def reply(review_id: str, body: ReplyIn, user: dict = Depends(require_roles("doctor"))):
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"id": 1})
    res = await db.reviews.update_one({"id": review_id, "doctor_id": (d or {}).get("id")},
                                      {"$set": {"reply": body.reply.strip(), "replied_at": datetime.now(timezone.utc).isoformat()}})
    if not res.matched_count:
        raise HTTPException(404, "Avis introuvable")
    return {"id": review_id, "reply": body.reply.strip()}


@admin_router.get("")
async def all_reviews(user: dict = Depends(require_roles("admin"))):
    items = await db.reviews.find({}, PUBLIC).sort("created_at", -1).to_list(300)
    names = {d["id"]: d["name"] for d in await db.doctors.find({"id": {"$in": list({r["doctor_id"] for r in items})}}, {"id": 1, "name": 1}).to_list(300)}
    for r in items:
        r["doctor_name"] = names.get(r["doctor_id"])
    return {"items": items}


@admin_router.patch("/{review_id}")
async def hide_review(review_id: str, body: HideIn, user: dict = Depends(require_roles("admin"))):
    r = await db.reviews.find_one_and_update({"id": review_id}, {"$set": {"hidden": body.hidden}})
    if not r:
        raise HTTPException(404, "Avis introuvable")
    await refresh_doctor_rating(r["doctor_id"])
    return {"id": review_id, "hidden": body.hidden}
