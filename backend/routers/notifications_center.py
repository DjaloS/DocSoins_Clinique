"""Cloche de notifications, désinscription des relances, suivi Brevo, journal admin des e-mails, vérification e-mail."""
import hmac
import os
import secrets
import hashlib
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr

from database import db
from auth import get_current_user, require_roles
from mailer import deliver, unsubscribe_token

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
# Livraison uniquement : ouvertures et clics ne sont pas suivis.
STATUS = {"delivered": "delivered", "hard_bounce": "bounced", "soft_bounce": "bounced", "blocked": "blocked",
          "spam": "spam", "invalid_email": "failed", "error": "failed"}
FAILED = ["failed", "bounced", "blocked", "spam"]


def webhook_token() -> str:
    return hmac.new(os.environ["JWT_SECRET"].encode(), b"brevo-webhook", hashlib.sha256).hexdigest()[:40]


@router.get("/mine")
async def mine(user: dict = Depends(get_current_user)):
    uid = str(user["_id"])
    items = await db.notifications.find({"user_id": uid}, {"_id": 0}).sort("created_at", -1).to_list(30)
    return {"items": items, "unread": await db.notifications.count_documents({"user_id": uid, "read": False})}


@router.post("/mine/read")
async def mark_read(user: dict = Depends(get_current_user)):
    await db.notifications.update_many({"user_id": str(user["_id"]), "read": False}, {"$set": {"read": True}})
    return {"ok": True}


@router.get("/unsubscribe/{uid}/{token}", response_class=HTMLResponse)
async def unsubscribe(uid: str, token: str):
    if not ObjectId.is_valid(uid) or not hmac.compare_digest(token, unsubscribe_token(uid)):
        raise HTTPException(404, "Lien invalide")
    await db.users.update_one({"_id": ObjectId(uid)}, {"$set": {"email_optout": True}})
    return "<p style='font-family:Arial;padding:24px'>Vous ne recevrez plus les relances DocSoins. Les codes de sécurité et confirmations de rendez-vous restent envoyés.</p>"


@router.post("/brevo-webhook/{secret}")
async def brevo_webhook(secret: str, request: Request):
    """Authenticité : jeton secret dans l'URL (comparaison à temps constant) ; tout autre appel → 404."""
    if not hmac.compare_digest(secret, webhook_token()):
        raise HTTPException(404, "Not found")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "JSON invalide")
    for ev in (body if isinstance(body, list) else [body]):
        if not isinstance(ev, dict):
            continue
        status = STATUS.get(ev.get("event"))
        if status and ev.get("message-id"):
            q = {"message_id": ev["message-id"]}
            if status == "delivered":
                q["status"] = {"$nin": FAILED}
            await db.email_log.update_one(q, {"$set": {"status": status, "error": ev.get("reason"), "event_at": ev.get("date")}})
    return {"ok": True}


@router.get("/admin/emails")
async def admin_emails(user: dict = Depends(require_roles("admin"))):
    items = await db.email_log.find({}, {"_id": 0, "message_id": 0, "to_hash": 0}).sort("at", -1).to_list(200)
    rows = await db.email_log.aggregate([{"$match": {"status": {"$in": FAILED}, "to_hash": {"$ne": None}}},
                                         {"$group": {"_id": "$to_hash", "to": {"$first": "$to"}, "n": {"$sum": 1}, "last": {"$max": "$at"}}},
                                         {"$match": {"n": {"$gte": 2}}}, {"$sort": {"n": -1}}]).to_list(50)
    return {"items": items, "repeated_failures": [{"to": r["to"], "count": r["n"], "last": r["last"]} for r in rows]}


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


async def send_verification(user: dict) -> str:
    token = secrets.token_urlsafe(24)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"email_verify_hash": _hash(token), "email_verified": False,
                              "email_verify_expires": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()}})
    base = os.environ.get("FRONTEND_URL", "").rstrip("/")
    return await deliver(user, "verify", "Vérifiez votre adresse e-mail", ["Confirmez votre adresse pour recevoir vos rendez-vous et reçus."],
                         link=f"{base}/api/notifications/verify-email/{token}", link_label="Vérifier mon e-mail", in_app=False)


@router.get("/verify-email/{token}", response_class=HTMLResponse)
async def verify_email(token: str):
    u = await db.users.find_one({"email_verify_hash": _hash(token), "email_verify_expires": {"$gt": datetime.now(timezone.utc).isoformat()}})
    if not u:
        raise HTTPException(400, "Lien expiré ou invalide")
    await db.users.update_one({"_id": u["_id"]}, {"$set": {"email_verified": True}, "$unset": {"email_verify_hash": ""}})
    return "<p style='font-family:Arial;padding:24px'>Adresse e-mail vérifiée. Vous pouvez fermer cette page.</p>"


class EmailIn(BaseModel):
    email: EmailStr


@router.put("/me/email")
async def set_email(body: EmailIn, user: dict = Depends(require_roles("patient"))):
    email = body.email.lower()
    if await db.users.find_one({"email": email, "_id": {"$ne": user["_id"]}}):
        raise HTTPException(400, "Cet e-mail est déjà utilisé")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"email": email}})
    await send_verification({**user, "email": email})
    return {"email": email, "email_verified": False}
