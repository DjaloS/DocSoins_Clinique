"""Inscription et connexion patient par numéro de téléphone (sans code SMS pour l'instant), e-mail ajouté ensuite, outils du secrétariat."""
import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import phonenumbers
from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

from auth import (_is_locked, _mfa_challenge, _set_auth_cookies, create_access_token, create_refresh_token,
                  forgot_password, ForgotIn, get_current_user, hash_password, is_trusted, require_roles, verify_password)
from bot_guard import verify_turnstile
from database import db, serialize_user
from settings_store import get_settings

router = APIRouter(prefix="/api", tags=["phone-auth"])
NO_EMAIL = "@sans-email.guidoc"
# Prévu pour plus tard : vérification du numéro par code SMS (6 chiffres, 10 min). Désactivé, aucun fournisseur branché.
SMS_VERIFICATION_ENABLED = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def real_email(u: dict) -> str | None:
    e = (u or {}).get("email") or ""
    return None if not e or e.endswith(NO_EMAIL) or e.endswith(".local") else e


def to_e164(raw: str, country: str) -> str:
    try:
        n = phonenumbers.parse(raw, (country or "GN").upper())
    except phonenumbers.NumberParseException:
        n = None
    if not n or not phonenumbers.is_valid_number(n):
        raise HTTPException(400, "Numéro de téléphone invalide pour ce pays")
    return phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)


def pretty(e164: str) -> str:
    return phonenumbers.format_number(phonenumbers.parse(e164), phonenumbers.PhoneNumberFormat.INTERNATIONAL)


def check_pw(pw: str) -> None:
    if len(pw) < 8 or not any(c.isdigit() for c in pw):
        raise HTTPException(400, "Mot de passe : 8 caractères minimum, avec au moins un chiffre.")


async def _enabled() -> None:
    if not (await get_settings()).get("phone_signup_enabled", True):
        raise HTTPException(403, "L'inscription par téléphone est désactivée.")


def _device(request: Request) -> str:
    ip = request.client.host if request.client else "?"
    return hashlib.sha256(f"{ip}|{request.headers.get('user-agent', '')}".encode()).hexdigest()


def _session(response: Response, user: dict) -> dict:
    uid, ver = str(user["_id"]), user.get("token_version", 0)
    _set_auth_cookies(response, create_access_token(uid, user["email"], "patient", ver), create_refresh_token(uid, ver))
    return serialize_user(user)


# ----------------------------- Patient : inscription et connexion -----------------------------
class PhoneRegisterIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    phone: str = Field(min_length=6, max_length=24)
    country: str = Field(min_length=2, max_length=2)
    password: str = Field(min_length=1, max_length=128)
    turnstile_token: str | None = None


@router.post("/auth/phone/register")
async def phone_register(body: PhoneRegisterIn, request: Request, response: Response):
    await _enabled()
    await verify_turnstile(body.turnstile_token, request.client.host if request.client else None)
    dev, since = _device(request), (_now() - timedelta(hours=1)).isoformat()
    if await db.phone_signups.count_documents({"device": dev, "at": {"$gt": since}}) >= 5:
        raise HTTPException(429, "Trop de comptes créés depuis cet appareil. Réessayez dans une heure.")
    check_pw(body.password)
    e164 = to_e164(body.phone, body.country)
    if await db.users.find_one({"login_phone": e164}, {"_id": 1}):
        raise HTTPException(409, "Ce numéro a déjà un compte. Connectez-vous.")
    await db.phone_signups.insert_one({"device": dev, "at": _now().isoformat()})
    # Jamais relié automatiquement à un patient créé au cabinet : nouveau compte, sans accès à aucun dossier existant.
    doc = {"email": f"tel-{uuid.uuid4().hex}{NO_EMAIL}", "login_phone": e164, "phone": pretty(e164), "phone_verified": False,
           "signup_method": "phone", "password_hash": hash_password(body.password), "name": body.name.strip(), "role": "patient",
           "notify_channels": ["EMAIL"], "token_version": 0, "created_at": _now().isoformat()}
    doc["_id"] = (await db.users.insert_one(dict(doc))).inserted_id
    return _session(response, doc)


class PhoneLoginIn(BaseModel):
    phone: str = Field(min_length=6, max_length=24)
    country: str = Field(min_length=2, max_length=2)
    password: str
    turnstile_token: str | None = None


@router.post("/auth/phone/login")
async def phone_login(body: PhoneLoginIn, request: Request, response: Response):
    await _enabled()
    e164 = to_e164(body.phone, body.country)
    key = f"phone:{e164}"
    if await _is_locked(key):
        raise HTTPException(429, "Trop de tentatives. Réessayez dans 15 minutes.")
    await verify_turnstile(body.turnstile_token, request.client.host if request.client else None)
    user = await db.users.find_one({"login_phone": e164, "role": "patient"})
    if not user or not verify_password(body.password, user.get("password_hash") or ""):
        await db.login_attempts.insert_one({"identifier": key, "email": key, "created_at": _now().isoformat()})
        raise HTTPException(401, "Numéro ou mot de passe incorrect")
    await db.login_attempts.delete_many({"email": key})
    if user.get("account_status") == "BLOCKED":
        from auth import BLOCKED_MSG
        raise HTTPException(403, BLOCKED_MSG)
    if user.get("mfa_enabled") and not await is_trusted(request, user):
        return await _mfa_challenge(str(user["_id"]))
    from account_delete import reactivate_if_pending
    reactivated = await reactivate_if_pending(user)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": _now().isoformat()}})
    return {**_session(response, user), **({"reactivated": True} if reactivated else {})}


class PhoneForgotIn(BaseModel):
    phone: str = Field(min_length=6, max_length=24)
    country: str = Field(min_length=2, max_length=2)


@router.post("/auth/phone/forgot")
async def phone_forgot(body: PhoneForgotIn, request: Request, background_tasks: BackgroundTasks):
    await _enabled()
    dev, since = f"forgot:{_device(request)}", (_now() - timedelta(hours=1)).isoformat()
    if await db.phone_signups.count_documents({"device": dev, "at": {"$gt": since}}) >= 10:
        raise HTTPException(429, "Trop de demandes. Réessayez dans une heure.")
    await db.phone_signups.insert_one({"device": dev, "at": _now().isoformat()})
    user = await db.users.find_one({"login_phone": to_e164(body.phone, body.country)})
    email = real_email(user)
    if email:
        await forgot_password(ForgotIn(email=email), background_tasks)
        return {"mode": "email"}
    return {"mode": "none"}


class ChangePwIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/auth/change-password")
async def change_password(body: ChangePwIn, response: Response, user: dict = Depends(get_current_user)):
    full = await db.users.find_one({"_id": user["_id"]})
    if not verify_password(body.current_password, full.get("password_hash") or ""):
        raise HTTPException(401, "Mot de passe actuel incorrect")
    check_pw(body.new_password)
    ver = full.get("token_version", 0) + 1
    await db.users.update_one({"_id": full["_id"]}, {"$set": {"password_hash": hash_password(body.new_password), "token_version": ver,
                                                              "password_changed_at": _now().isoformat()}, "$unset": {"must_change_password": ""}})
    uid = str(full["_id"])
    _set_auth_cookies(response, create_access_token(uid, full["email"], full["role"], ver), create_refresh_token(uid, ver))
    return serialize_user({**full, "token_version": ver, "must_change_password": False})


# ----------------------------- Ajouter un e-mail (code de vérification) -----------------------------
class EmailAddIn(BaseModel):
    email: EmailStr


def _h(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


@router.post("/auth/email/add-code")
async def email_add_code(body: EmailAddIn, user: dict = Depends(require_roles("patient"))):
    email = body.email.lower()
    if await db.users.find_one({"email": email, "_id": {"$ne": user["_id"]}}, {"_id": 1}):
        raise HTTPException(409, "Cet e-mail est déjà utilisé par un autre compte")
    prev = (user.get("email_add") or {}).get("sent_at", "")
    if prev > (_now() - timedelta(seconds=60)).isoformat():
        raise HTTPException(429, "Patientez une minute avant de demander un nouveau code.")
    code = f"{secrets.randbelow(10**6):06d}"
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"email_add": {"email": email, "hash": _h(code), "attempts": 0, "sent_at": _now().isoformat(),
                                                                            "expires_at": (_now() + timedelta(minutes=15)).isoformat()}}})
    from mailer import deliver
    await deliver(user, "account", "Votre code de vérification", [f"Votre code pour ajouter cet e-mail à votre compte DocSoins : {code}. Il est valable 15 minutes."],
                  email=email, in_app=False)
    return {"sent_to": email}


class EmailVerifyIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/auth/email/verify")
async def email_verify(body: EmailVerifyIn, user: dict = Depends(require_roles("patient"))):
    c = user.get("email_add") or {}
    if not c or c["expires_at"] < _now().isoformat() or c.get("attempts", 0) >= 5:
        raise HTTPException(410, "Code expiré. Demandez un nouveau code.")
    if not hmac.compare_digest(_h(body.code), c["hash"]):
        await db.users.update_one({"_id": user["_id"]}, {"$inc": {"email_add.attempts": 1}})
        raise HTTPException(400, "Code incorrect")
    if await db.users.find_one({"email": c["email"], "_id": {"$ne": user["_id"]}}, {"_id": 1}):
        raise HTTPException(409, "Cet e-mail est déjà utilisé par un autre compte")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"email": c["email"], "email_verified": True}, "$unset": {"email_add": ""}})
    return serialize_user({**user, "email": c["email"], "email_verified": True})


# ----------------------------- Secrétariat : compte en ligne -----------------------------
async def _followed(user: dict, pid: str) -> None:
    from routers.patients import followed_patient_ids
    if pid not in await followed_patient_ids(user):
        raise HTTPException(403, "Ce patient n'est pas suivi par votre cabinet")


async def _log(user: dict, pid: str, action: str) -> None:
    await db.record_access_log.insert_one({"id": str(uuid.uuid4()), "patient_id": pid, "actor_id": str(user["_id"]), "actor_name": user.get("name"),
                                           "actor_role": user["role"], "action": action, "at": _now().isoformat()})


@router.get("/staff/online-account")
async def find_online(phone: str, country: str = "GN", user: dict = Depends(require_roles("doctor", "secretary"))):
    a = await db.users.find_one({"login_phone": to_e164(phone, country), "role": "patient"})
    if not a:
        raise HTTPException(404, "Aucun compte en ligne avec ce numéro")
    from routers.patients import followed_patient_ids
    linked = bool(a.get("claimed_at")) or not a.get("signup_method")
    return {"id": str(a["_id"]), "name": a.get("name"), "phone": a.get("phone"), "created_at": a.get("created_at"), "linked": linked,
            "followed": str(a["_id"]) in await followed_patient_ids(user)}


class LinkIn(BaseModel):
    account_id: str
    patient_id: str


@router.post("/staff/online-account/link")
async def link_online(body: LinkIn, user: dict = Depends(require_roles("doctor", "secretary"))):
    await _followed(user, body.patient_id)
    if not (ObjectId.is_valid(body.account_id) and ObjectId.is_valid(body.patient_id)):
        raise HTTPException(400, "Identifiant invalide")
    w = await db.users.find_one({"_id": ObjectId(body.patient_id), "role": "patient", "walk_in": True, "claimed_at": {"$exists": False}})
    acc = await db.users.find_one({"_id": ObjectId(body.account_id), "role": "patient", "login_phone": {"$exists": True}})
    if not w or not acc:
        raise HTTPException(404, "Dossier du cabinet ou compte en ligne introuvable")
    from routers.claim import merge_into
    await merge_into(w, acc)
    await _log(user, body.patient_id, "Rattachement au compte en ligne après vérification d'identité au cabinet")
    return {"linked": True, "patient_id": body.patient_id}


class TempPwIn(BaseModel):
    account_id: str


@router.post("/staff/online-account/temp-password")
async def temp_password(body: TempPwIn, user: dict = Depends(require_roles("doctor", "secretary"))):
    await _followed(user, body.account_id)
    acc = await db.users.find_one({"_id": ObjectId(body.account_id), "role": "patient", "login_phone": {"$exists": True}})
    if not acc:
        raise HTTPException(404, "Compte en ligne introuvable")
    pw = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz") for _ in range(6)) + "".join(secrets.choice("23456789") for _ in range(2))
    await db.users.update_one({"_id": acc["_id"]}, {"$set": {"password_hash": hash_password(pw), "must_change_password": True},
                                                    "$inc": {"token_version": 1}})
    await db.login_attempts.delete_many({"email": f"phone:{acc['login_phone']}"})
    await _log(user, body.account_id, "Mot de passe provisoire créé au cabinet après vérification d'identité")
    return {"temp_password": pw}
