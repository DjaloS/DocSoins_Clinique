"""Webhook public des accusés de réception (DLR) SMS."""
import hmac
import json
import os
from datetime import datetime, timezone
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request

from database import db

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])

DELIVERED = {"DELIVERED", "DELIVRD", "SUCCESS", "SENT_DELIVERED"}
FAILED = {"UNDELIVERED", "UNDELIV", "FAILED", "REJECTED", "ERROR", "UNKNOWN_NUMBER"}
EXPIRED = {"EXPIRED"}


def _normalize(raw: str) -> str:
    s = (raw or "").strip().upper()
    if s in DELIVERED:
        return "DELIVERED"
    if s in EXPIRED:
        return "EXPIRED"
    return "UNDELIVERED" if s in FAILED else "PENDING"


async def _payload(request: Request) -> dict:
    raw = await request.body()
    try:
        data = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        data = {k: v[0] for k, v in parse_qs(raw.decode(errors="ignore")).items()}
    return data if isinstance(data, dict) else {}


@router.post("/webhook/sms-dlr")
async def sms_dlr(request: Request):
    expected = os.environ["GUIDOC_DLR_TOKEN"]
    supplied = request.query_params.get("token") or request.headers.get("x-webhook-token") or ""
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(401, "Jeton webhook invalide")
    data = await _payload(request)
    message_id = data.get("messageid") or data.get("message_id") or data.get("id")
    if not message_id:
        raise HTTPException(400, "messageid manquant")
    status = _normalize(str(data.get("status") or data.get("state") or ""))
    res = await db.appointments.update_many({"sms_message_id": str(message_id)}, {"$set": {
        "sms_status": status, "sms_status_at": datetime.now(timezone.utc).isoformat()}})
    return {"status": "ok", "sms_status": status, "updated": res.modified_count}
