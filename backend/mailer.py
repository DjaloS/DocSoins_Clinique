"""Service de notification unique : notification dans l'application + e-mail Brevo (SMS à brancher plus tard ici).
Aucune information médicale dans les messages. Clé BREVO_API_KEY lue côté serveur uniquement, jamais journalisée."""
import hashlib
import hmac
import logging
import os
import uuid
from datetime import datetime, timezone
from html import escape

import httpx
from bson import ObjectId

from database import db

logger = logging.getLogger(__name__)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
DEMO_DOMAIN = "@keneya.gn"
REPLY_TO = "contact@docsoins.com"
KINDS = {"appointment": "Rendez-vous", "reminder": "Rappel", "waitlist": "Liste d'attente", "rx": "Ordonnance",
         "followup": "Contrôle", "document": "Document", "receipt": "Reçu", "payout_reminder": "Relance encaissement",
         "security": "Alerte de sécurité", "verify": "Vérification e-mail", "subscription": "Abonnement", "info": "Information", "welcome": "Bienvenue",
         "doctor_decision": "Inscription médecin", "password_reset": "Mot de passe"}


def mask_email(e: str | None) -> str:
    if not e or "@" not in e:
        return "aucune"
    name, dom = e.split("@", 1)
    return f"{name[:2]}•••@{dom}"


def unsubscribe_token(user_id: str) -> str:
    return hmac.new(os.environ["JWT_SECRET"].encode(), f"unsub:{user_id}".encode(), hashlib.sha256).hexdigest()[:32]


def _html(subject: str, lines: list[str], link: str | None, link_label: str, unsub: str | None) -> str:
    body = "".join(f"<p style='margin:0 0 12px;font-size:15px;line-height:1.5'>{escape(t)}</p>" for t in lines)
    btn = (f"<p style='margin:20px 0'><a href='{escape(link)}' style='background:#1F5FD1;color:#fff;padding:12px 20px;font-weight:bold;"
           f"border-radius:10px;text-decoration:none;display:inline-block'>{escape(link_label)}</a></p>") if link else ""
    foot = f"<p style='font-size:12px;color:#8a9a92'><a href='{escape(unsub)}' style='color:#8a9a92'>Se désinscrire des relances</a></p>" if unsub else ""
    return ("<div style='font-family:Poppins,Arial,sans-serif;max-width:520px;margin:auto;padding:20px;color:#0B3A5C'>"
            "<p style='font-size:26px;font-weight:700;letter-spacing:-0.03em;margin:0 0 16px'><span style='color:#0B3A5C'>Doc</span><span style='color:#1F5FD1'>Soins</span></p>"
            f"<h1 style='font-size:18px;margin:0 0 14px'>{escape(subject)}</h1>{body}{btn}"
            "<hr style='border:none;border-top:1px solid #e2e8f0;margin:20px 0'>"
            f"<p style='font-size:12px;color:#8a9a92'>Message automatique DocSoins. Il ne contient aucune information médicale. Contact : contact@docsoins.com</p>{foot}</div>")


async def _brevo(to: str, subject: str, html: str) -> tuple[str, str | None, str | None]:
    key = os.environ.get("BREVO_API_KEY")
    if not key:
        return "failed", None, "BREVO_API_KEY non configurée"
    payload = {"sender": {"email": os.environ["EMAIL_FROM"], "name": os.environ.get("EMAIL_FROM_NAME") or "DocSoins"},
               "replyTo": {"email": REPLY_TO, "name": "DocSoins"},
               "to": [{"email": to}], "subject": subject, "htmlContent": html,
               "headers": {"X-Mailin-Track-Opened": "false", "X-Mailin-Track-Click": "false"}}
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(BREVO_URL, json=payload, headers={"api-key": key, "accept": "application/json"})
        if r.status_code >= 400:
            return "failed", None, f"Brevo HTTP {r.status_code}"
        return "sent", r.json().get("messageId"), None
    except httpx.HTTPError as e:
        return "failed", None, type(e).__name__


ACCOUNT_KINDS = {"security", "test", "password_reset", "verify_email", "admin_login", "welcome", "doctor_decision"}  # e-mails de compte : toujours envoyés


async def email_channel_on() -> bool:
    from settings_store import get_notif_settings
    return bool((await get_notif_settings())["channels"]["email"]["enabled"])


async def deliver(user: dict | None, kind: str, subject: str, lines: list[str], *, link: str | None = None,
                  link_label: str = "Ouvrir DocSoins", relance: bool = False, email: str | None = None, in_app: bool = True) -> str:
    """Notification dans l'application + e-mail. Retourne sent | failed | skipped."""
    now = datetime.now(timezone.utc).isoformat()
    uid = str(user["_id"]) if user and user.get("_id") else None
    # Même notification déjà non lue : on la remonte au lieu d'en créer un doublon.
    if uid and in_app and not (await db.notifications.update_one({"user_id": uid, "title": subject, "body": " ".join(lines), "read": False},
                                                                 {"$set": {"created_at": now}})).matched_count:
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "kind": kind, "title": subject,
                                           "body": " ".join(lines), "link": link, "read": False, "created_at": now})
    to = email or (user or {}).get("email")
    if kind not in ACCOUNT_KINDS and not await email_channel_on():
        await db.email_log.insert_one({"id": str(uuid.uuid4()), "at": now, "kind": kind, "to": mask_email(to) if to else None, "status": "skipped",
                                       "error": "e-mail désactivé dans l'admin"})
        return "skipped"
    if not to or to.endswith(".local") or to.endswith("@sans-email.guidoc") or (relance and (user or {}).get("email_optout")):
        status, mid, err = "skipped", None, "désinscrit" if to and relance and (user or {}).get("email_optout") else "pas d'e-mail"
    elif to.lower().endswith(DEMO_DOMAIN):
        status, mid, err = "simulated", None, "Envoi simulé (compte de démonstration)"
    else:
        base = os.environ.get("FRONTEND_URL", "").rstrip("/")
        unsub = f"{base}/api/notifications/unsubscribe/{uid}/{unsubscribe_token(uid)}" if relance and uid else None
        status, mid, err = await _brevo(to, f"{subject} | DocSoins", _html(subject, lines, link, link_label, unsub))
    to_hash = hashlib.sha256(to.lower().encode()).hexdigest() if to else None
    await db.email_log.insert_one({"id": str(uuid.uuid4()), "at": now, "kind": kind, "to": mask_email(to), "status": status,
                                   "message_id": mid, "error": err, "to_hash": to_hash})
    if err and status == "failed":
        logger.warning("E-mail %s non envoyé : %s", kind, err)
    return status


async def user_by_phone(phone: str | None) -> dict | None:
    import re
    d = re.sub(r"\D", "", phone or "")[-9:]
    if len(d) < 8:
        return None
    return await db.users.find_one({"phone": {"$regex": r"\D*".join(d) + r"\D*$"}})


async def user_by_id(uid: str | None) -> dict | None:
    return await db.users.find_one({"_id": ObjectId(uid)}) if uid and ObjectId.is_valid(uid) else None
