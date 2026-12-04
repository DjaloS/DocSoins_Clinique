"""Brouillon de consultation enregistré sur le serveur (chiffré), repris après déconnexion ou changement d'appareil."""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from security import encrypt_json, decrypt_json

router = APIRouter(prefix="/api/consult-drafts", tags=["consult-drafts"])
doctor_only = require_roles("doctor")


class DraftIn(BaseModel):
    patient_name: str = Field("", max_length=200)
    step: str = Field("1", pattern=r"^[1-8]$")
    data: dict


def _meta(d: dict) -> dict:
    return {k: d.get(k) for k in ("patient_id", "patient_name", "step", "started_at", "updated_at")}


@router.get("")
async def list_drafts(user: dict = Depends(doctor_only)):
    items = await db.consult_drafts.find({"doctor_user_id": str(user["_id"])}, {"_id": 0}).sort("updated_at", -1).to_list(20)
    return {"items": [_meta(d) for d in items]}


@router.get("/{patient_id}")
async def get_draft(patient_id: str, user: dict = Depends(doctor_only)):
    d = await db.consult_drafts.find_one({"doctor_user_id": str(user["_id"]), "patient_id": patient_id}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Aucun brouillon")
    return {**_meta(d), "data": decrypt_json(d.get("data")) or {}}


@router.put("/{patient_id}")
async def save_draft(patient_id: str, body: DraftIn, user: dict = Depends(doctor_only)):
    if len(json.dumps(body.data)) > 300_000:
        raise HTTPException(413, "Brouillon trop volumineux")
    now = datetime.now(timezone.utc).isoformat()
    ref = (body.data or {}).get("consultRef")
    if ref and await db.consultations.find_one({"client_ref": ref, "status": "DONE"}, {"_id": 1}):
        return {"ok": True, "ignored": "finished"}
    await db.consult_drafts.update_one(
        {"doctor_user_id": str(user["_id"]), "patient_id": patient_id},
        {"$set": {"patient_name": body.patient_name, "step": body.step, "data": encrypt_json(body.data), "updated_at": now},
         "$setOnInsert": {"started_at": now}}, upsert=True)
    return {"saved_at": now}


@router.delete("/{patient_id}")
async def delete_draft(patient_id: str, user: dict = Depends(doctor_only)):
    r = await db.consult_drafts.delete_one({"doctor_user_id": str(user["_id"]), "patient_id": patient_id})
    return {"deleted": r.deleted_count}
