"""Appareils de confiance et confirmation par code avant une action sensible."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, _consume_code
from security import decrypt_data
from trusted_device import TRUST_COOKIE, STEP_UP_MINUTES, current_device_hash

router = APIRouter(prefix="/api/auth", tags=["devices"])


@router.get("/devices")
async def devices(request: Request, user: dict = Depends(get_current_user)):
    mine = current_device_hash(request)
    now = datetime.now(timezone.utc).isoformat()
    docs = await db.trusted_devices.find({"user_id": str(user["_id"]), "expires_at": {"$gt": now},
                                          "epoch": user.get("security_epoch", 0)}).sort("last_used_at", -1).to_list(50)
    return {"items": [{"id": d["id"], "device": d["device"], "browser": d["browser"], "last_used_at": d["last_used_at"],
                       "expires_at": d["expires_at"], "current": d["token_hash"] == mine} for d in docs]}


@router.delete("/devices/{device_id}")
async def remove_device(device_id: str, user: dict = Depends(get_current_user)):
    res = await db.trusted_devices.delete_one({"id": device_id, "user_id": str(user["_id"])})
    if not res.deleted_count:
        raise HTTPException(404, "Appareil introuvable")
    return {"ok": True}


@router.post("/devices/revoke-all")
async def revoke_all(response: Response, user: dict = Depends(get_current_user)):
    """Retire tous les appareils de confiance et ferme toutes les sessions, y compris celle-ci."""
    await db.trusted_devices.delete_many({"user_id": str(user["_id"])})
    await db.users.update_one({"_id": user["_id"]}, {"$inc": {"token_version": 1}})
    for c in ("access_token", "refresh_token"):
        response.delete_cookie(c, path="/")
    response.delete_cookie(TRUST_COOKIE, path="/api/auth")
    return {"ok": True}


class StepUpIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/step-up")
async def step_up(body: StepUpIn, user: dict = Depends(get_current_user)):
    if not user.get("mfa_enabled"):
        raise HTTPException(400, "Double authentification non activée")
    if not await _consume_code(user, decrypt_data(user["mfa_secret"]), body.code):
        raise HTTPException(401, "Code incorrect")
    until = (datetime.now(timezone.utc) + timedelta(minutes=STEP_UP_MINUTES)).isoformat()
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"step_up_until": until}})
    return {"until": until}
