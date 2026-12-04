"""Appareils de confiance (30 j), confirmation pour actions sensibles et inactivité des comptes pros."""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response

from database import db

TRUST_COOKIE = "gd_trust"
TRUST_DAYS = 30
STEP_UP_MINUTES = 5
IDLE_HOURS = 12
STEP_UP_REQUIRED = "STEP_UP_REQUIRED"


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def describe_ua(ua: str) -> tuple[str, str]:
    u = (ua or "").lower()
    device = "Téléphone" if any(k in u for k in ("iphone", "android", "mobile")) else "Tablette" if "ipad" in u else "Ordinateur"
    browser = next((n for k, n in (("edg/", "Edge"), ("opr/", "Opera"), ("samsungbrowser", "Samsung Internet"), ("chrome", "Chrome"),
                                   ("firefox", "Firefox"), ("safari", "Safari")) if k in u), "Navigateur")
    return device, browser


async def create_trust(response: Response, request: Request, user: dict) -> None:
    token = secrets.token_urlsafe(32)
    device, browser = describe_ua(request.headers.get("user-agent", ""))
    now = _now()
    await db.trusted_devices.insert_one({"id": str(uuid.uuid4()), "user_id": str(user["_id"]), "token_hash": _h(token),
                                         "device": device, "browser": browser, "created_at": now.isoformat(),
                                         "last_used_at": now.isoformat(), "expires_at": (now + timedelta(days=TRUST_DAYS)).isoformat(),
                                         "epoch": user.get("security_epoch", 0)})
    response.set_cookie(TRUST_COOKIE, token, httponly=True, secure=True, samesite="strict",
                        max_age=TRUST_DAYS * 86400, path="/api/auth")


async def is_trusted(request: Request, user: dict) -> bool:
    token = request.cookies.get(TRUST_COOKIE)
    if not token or user.get("mfa_force"):
        return False
    doc = await db.trusted_devices.find_one({"token_hash": _h(token), "user_id": str(user["_id"])})
    if not doc or doc["expires_at"] < _now().isoformat() or doc.get("epoch", 0) != user.get("security_epoch", 0):
        return False
    await db.trusted_devices.update_one({"_id": doc["_id"]}, {"$set": {"last_used_at": _now().isoformat()}})
    return True


def current_device_hash(request: Request) -> str | None:
    token = request.cookies.get(TRUST_COOKIE)
    return _h(token) if token else None


async def reset_security(user_id) -> None:
    """Changement de mot de passe, téléphone ou email : tous les appareils de confiance sont retirés."""
    await db.trusted_devices.delete_many({"user_id": str(user_id)})
    await db.users.update_one({"_id": user_id}, {"$inc": {"security_epoch": 1}, "$unset": {"step_up_until": ""}})


def assert_not_idle(user: dict, pro_roles: tuple) -> None:
    last = user.get("last_seen_at")
    if user.get("role") in pro_roles and last and last < (_now() - timedelta(hours=IDLE_HOURS)).isoformat():
        raise HTTPException(401, "Session expirée après 12 h d'inactivité. Reconnectez-vous.")


async def touch(user: dict) -> None:
    last = user.get("last_seen_at")
    if not last or last < (_now() - timedelta(minutes=5)).isoformat():
        await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": _now().isoformat()}})


def assert_step_up(user: dict) -> None:
    if user.get("mfa_enabled") and (user.get("step_up_until") or "") < _now().isoformat():
        raise HTTPException(403, STEP_UP_REQUIRED)
