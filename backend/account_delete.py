"""Suppression du compte patient : code e-mail, désactivation 30 jours, réactivation à la connexion, purge définitive."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_roles, verify_password
from database import db
from notify import notify_user

router = APIRouter(prefix="/api/account", tags=["account"])
GRACE_DAYS = 30
ACTIVE = ("PENDING", "CONFIRMED")


def real_email(u: dict) -> str | None:
    e = (u or {}).get("email") or ""
    return None if not e or e.endswith("@sans-email.guidoc") or e.endswith(".local") else e


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _h(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _fr(d: datetime) -> str:
    return d.strftime("%d/%m/%Y")


async def _log(action: str) -> None:
    # Journal admin : seulement un compteur, sans nom ni donnée médicale.
    await db.admin_audit_logs.insert_one({"action": action, "actor": "patient", "target": None, "at": _now().isoformat()})


@router.get("/deletion")
async def deletion_info(user: dict = Depends(require_roles("patient"))):
    pid = str(user["_id"])
    upcoming = await db.appointments.count_documents({"patient_id": pid, "status": {"$in": list(ACTIVE)}, "date": {"$gte": _now().strftime("%Y-%m-%d")}})
    return {"upcoming": upcoming, "grace_days": GRACE_DAYS, "google": bool(user.get("google_sub")), "email": real_email(user),
            "needs_password": bool(user.get("login_phone"))}


class RequestIn(BaseModel):
    confirm: str


@router.post("/deletion/request")
async def request_code(body: RequestIn, user: dict = Depends(require_roles("patient"))):
    if body.confirm.strip() != "SUPPRIMER":
        raise HTTPException(400, "Tapez SUPPRIMER pour confirmer")
    if not real_email(user):
        raise HTTPException(400, "Sans e-mail, confirmez avec votre mot de passe.")
    prev = (user.get("deletion_code") or {}).get("sent_at")
    if prev and prev > (_now() - timedelta(seconds=60)).isoformat():
        raise HTTPException(429, "Patientez une minute avant de demander un nouveau code.")
    code = f"{secrets.randbelow(10**6):06d}"
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"deletion_code": {"hash": _h(code), "attempts": 0, "sent_at": _now().isoformat(),
                                                                                 "expires_at": (_now() + timedelta(minutes=15)).isoformat()}}})
    await notify_user(user, f"Votre code pour supprimer votre compte DocSoins : {code}. Il est valable 15 minutes. "
                            "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message.", subject="Code de suppression de votre compte")
    return {"sent_to": user["email"]}


class ConfirmIn(BaseModel):
    code: str | None = Field(default=None, pattern=r"^\d{6}$")
    password: str | None = None
    confirm: str | None = None


@router.post("/deletion/confirm")
async def confirm(body: ConfirmIn, user: dict = Depends(require_roles("patient"))):
    if user.get("login_phone"):  # compte créé avec un numéro : mot de passe obligatoire
        full = await db.users.find_one({"_id": user["_id"]}, {"password_hash": 1})
        if not body.password or not verify_password(body.password, (full or {}).get("password_hash") or ""):
            raise HTTPException(401, "Mot de passe incorrect")
    if not real_email(user) and (body.confirm or "").strip() != "SUPPRIMER":
        raise HTTPException(400, "Tapez SUPPRIMER pour confirmer")
    if real_email(user):
        await _check_code(user, body.code or "")
    return await _deactivate(user)


async def _check_code(user: dict, code: str) -> None:
    c = user.get("deletion_code") or {}
    if not c or c["expires_at"] < _now().isoformat():
        raise HTTPException(410, "Code expiré. Demandez un nouveau code.")
    if c.get("attempts", 0) >= 5:
        raise HTTPException(429, "Trop d'essais. Demandez un nouveau code.")
    if _h(code) != c["hash"]:
        await db.users.update_one({"_id": user["_id"]}, {"$inc": {"deletion_code.attempts": 1}})
        raise HTTPException(400, "Code incorrect")


async def _deactivate(user: dict) -> dict:
    from routers.appointments import do_cancel
    from patient_notify import cancelled_by_patient
    pid, now = str(user["_id"]), _now()
    for a in await db.appointments.find({"patient_id": pid, "status": {"$in": list(ACTIVE)}, "date": {"$gte": now.strftime("%Y-%m-%d")}}, {"_id": 0}).to_list(200):
        await do_cancel(a, "patient", "Compte supprimé par le patient")
        await cancelled_by_patient(a)
    await db.record_shares.update_many({"patient_id": pid, "active": True}, {"$set": {"active": False, "revoked_at": now.isoformat()}})
    await db.waitlist.delete_many({"patient_id": pid})
    purge_on = now + timedelta(days=GRACE_DAYS)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"account_status": "DELETION_PENDING", "deletion_requested_at": now.isoformat(),
                                                             "purge_on": purge_on.isoformat()}, "$unset": {"deletion_code": ""}, "$inc": {"token_version": 1}})
    await notify_user(user, f"Votre compte sera supprimé définitivement le {_fr(purge_on)}. Reconnectez-vous avant cette date pour le réactiver.",
                      subject="Votre compte DocSoins est désactivé")
    await _log("account_deletion_requested")
    return {"purge_on": purge_on.isoformat()}


async def reactivate_if_pending(user: dict) -> bool:
    """Connexion pendant les 30 jours : le compte est réactivé."""
    if user.get("account_status") != "DELETION_PENDING":
        return False
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"account_status": "ACTIVE"}, "$unset": {"purge_on": "", "deletion_requested_at": ""}})
    user["account_status"] = "ACTIVE"
    await notify_user(user, "Votre compte DocSoins est réactivé. Vos rendez-vous annulés ne sont pas rétablis.", subject="Compte réactivé")
    await _log("account_reactivated")
    return True


async def purge_due() -> int:
    """Suppression définitive après 30 jours. Les documents écrits par les médecins restent dans leur dossier professionnel."""
    n = 0
    async for u in db.users.find({"account_status": "DELETION_PENDING", "purge_on": {"$lte": _now().isoformat()}}, {"_id": 1}):
        pid = str(u["_id"])
        for coll in ("records", "record_shares", "notifications", "patient_documents", "waitlist", "emergency_access", "record_access_log"):
            await db[coll].delete_many({"patient_id": pid})
        await db.notifications.delete_many({"user_id": pid})
        await db.users.delete_one({"_id": u["_id"]})
        await _log("account_deleted")
        n += 1
    return n
