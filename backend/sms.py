"""Notifications DocSoins (WhatsApp prioritaire, repli SMS), mode SIMULÉ tant que les clés sont absentes."""
import base64
import logging
import os
import re

import httpx

logger = logging.getLogger(__name__)


def sms_enabled() -> bool:
    return all(os.environ.get(k) for k in ("GUIDOC_SMS_API_URL", "GUIDOC_SMS_SERVICE_KEY",
                                            "GUIDOC_SMS_SECRET_KEY", "GUIDOC_SMS_SENDER_NAME"))


def _normalize(phone: str) -> str:
    n = re.sub(r"[^\d]", "", phone or "")
    return "224" + n if len(n) in (8, 9) else n


def _auth() -> str:
    raw = f"{os.environ['GUIDOC_SMS_SERVICE_KEY']}:{os.environ['GUIDOC_SMS_SECRET_KEY']}".encode()
    return "Basic " + base64.b64encode(raw).decode()


async def _post(payload: dict) -> dict:
    url = os.environ["GUIDOC_SMS_API_URL"].rstrip("/") + "/messages"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(url, json=payload, headers={"Authorization": _auth()})
    r.raise_for_status()
    data = r.json()
    return {"sent": True, "message_id": data.get("messageid") or data.get("message_id")}


async def send_sms(to: str, body: str, template: str | None = None, variables: list[str] | None = None) -> dict:
    """WhatsApp (modèle Meta approuvé) en priorité si configuré, sinon / en cas d'échec : SMS classique."""
    number = _normalize(to)
    if len(number) < 10:
        return {"sent": False, "reason": "no_number"}
    from database import db
    d9 = number[-9:]
    if await db.users.find_one({"email": {"$regex": r"@keneya\.gn$"}, "phone": {"$regex": r"\D*".join(d9) + r"\D*$"}}, {"_id": 1}):
        import uuid as _u
        from datetime import datetime as _dt, timezone as _tz
        await db.sms_log.insert_one({"id": str(_u.uuid4()), "at": _dt.now(_tz.utc).isoformat(), "to": "••••" + number[-4:],
                                     "status": "simulated", "error": "Envoi simulé (compte de démonstration)"})
        return {"sent": False, "simulated": True, "reason": "demo"}
    if not sms_enabled():
        logger.info("[NOTIF SIMULEE] -> ***%s", number[-4:])
        return {"sent": False, "simulated": True, "channel": "whatsapp" if template else "sms"}
    if template:
        try:
            res = await _post({"channel": "whatsapp", "to": [number], "template_name": template,
                               "template_variables": {"body": {str(i + 1): v for i, v in enumerate(variables or [])}}})
            return {**res, "channel": "whatsapp"}
        except Exception as e:
            logger.warning("WhatsApp indisponible, repli SMS: %s", type(e).__name__)
    try:
        res = await _post({"to": [number], "message": body[:1000], "sender_name": os.environ["GUIDOC_SMS_SENDER_NAME"]})
        return {**res, "channel": "sms"}
    except Exception as e:
        logger.error("Echec envoi SMS: %s", type(e).__name__)
        return {"sent": False, "error": "provider_error", "channel": "sms"}
