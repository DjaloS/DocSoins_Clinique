"""Authentification JWT (rôles) + réinitialisation de mot de passe (DocSoins)."""
import os
import hmac
import hashlib
import secrets as _secrets
from datetime import datetime, timezone, timedelta

import bcrypt
import pyotp
from password_policy import check_password
import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Request, Response, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel, EmailStr, Field

from database import db, serialize_user
from email_utils import send_password_reset_email
from bot_guard import verify_turnstile, verify_google_access_token
from trusted_device import create_trust, is_trusted, reset_security, assert_not_idle, touch
from djomy import guinea_local
from security import encrypt_data, decrypt_data
from subscription_lock import assert_subscription
from demo import DEMO_EMAILS, demo_enabled

PRO_ROLES = ("doctor", "secretary", "admin", "clinic")
MFA_EXEMPT = ("/api/auth", "/api/v1/auth")
MFA_ISSUER = "DocSoins"
MEDICAL_PREFIXES = ("/api/records", "/api/prescriptions", "/api/v1/prescriptions", "/api/reports", "/api/consultations",
                    "/api/care", "/api/followup", "/api/ai", "/api/icd10", "/api/drugs")
BLOCKED_MSG = "Votre compte est bloqué. Contactez contact@docsoins.com"
MEDICAL_DENIED = "Accès réservé au médecin : le secrétariat n'a pas accès aux ordonnances, comptes rendus ni au contenu médical."

JWT_ALGORITHM = "HS256"
ROLES = ("patient", "doctor", "secretary", "admin")

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
v1_auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth-v1"])


# ----------------------------- Hashing & JWT -----------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def get_jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def create_access_token(user_id: str, email: str, role: str, token_version: int = 0, incomplete: bool = False) -> str:
    payload = {"sub": user_id, "email": email, "role": role, "ver": token_version, "is_profile_incomplete": incomplete,
               "exp": datetime.now(timezone.utc) + timedelta(minutes=15), "type": "access"}
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: str, token_version: int = 0) -> str:
    payload = {"sub": user_id, "ver": token_version,
               "exp": datetime.now(timezone.utc) + timedelta(days=7), "type": "refresh"}
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def _set_auth_cookies(response: Response, access: str, refresh: str):
    response.set_cookie("access_token", access, httponly=True, secure=True, samesite="none", max_age=900, path="/")
    response.set_cookie("refresh_token", refresh, httponly=True, secure=True, samesite="none", max_age=604800, path="/")


# ----------------------------- Dependencies -----------------------------
def _extract_token(request: Request) -> str:
    token = request.cookies.get("access_token")
    auth_header = request.headers.get("Authorization", "")
    if not token and auth_header.startswith("Bearer "):
        token = auth_header[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Non authentifié")
    return token


def _decode_access(token: str) -> dict:
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Jeton expiré")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Jeton invalide")
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Type de jeton invalide")
    return payload


async def _assert_access_allowed(user: dict) -> None:
    if user.get("account_status") == "BLOCKED":
        raise HTTPException(status_code=403, detail=BLOCKED_MSG)
    if user.get("account_status") in ("REVOKED", "SUSPENDED"):
        raise HTTPException(status_code=403, detail="Accès révoqué")
    if user.get("role") != "admin":
        return
    member = await db.admin_users.find_one({"user_id": str(user["_id"])}, {"is_active": 1})
    if not member or not member.get("is_active"):
        raise HTTPException(status_code=403, detail="Accès révoqué")


async def get_current_user(request: Request) -> dict:
    payload = _decode_access(_extract_token(request))
    try:
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
    except (InvalidId, TypeError, KeyError):
        user = None
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable")
    if payload.get("ver", 0) != user.get("token_version", 0):
        raise HTTPException(status_code=401, detail="Session expirée")
    assert_not_idle(user, PRO_ROLES)
    await touch(user)
    await _assert_access_allowed(user)
    path = request.url.path
    if (user.get("role") == "admin" and not user.get("mfa_enabled") and not path.startswith(MFA_EXEMPT)
            and not (user.get("email") in DEMO_EMAILS and demo_enabled(request))):
        raise HTTPException(status_code=403, detail="Double authentification requise : activez Google Authenticator.")
    if (user.get("role") == "secretary" and path.startswith(MEDICAL_PREFIXES) and not path.endswith("/offline-key")
            and path != "/api/care/consent-state"):
        raise HTTPException(status_code=403, detail=MEDICAL_DENIED)
    await assert_subscription(user, path)
    return user


def require_roles(*roles):
    async def checker(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Accès refusé pour votre rôle")
        return user
    return checker


# ----------------------------- Brute force -----------------------------
MAX_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


async def _is_locked(email: str) -> bool:
    # Verrouillage par email (robuste derrière un proxy/load-balancer dont l'IP varie).
    since = datetime.now(timezone.utc) - timedelta(minutes=LOCKOUT_MINUTES)
    count = await db.login_attempts.count_documents(
        {"email": email, "created_at": {"$gt": since.isoformat()}}
    )
    return count >= MAX_ATTEMPTS


# ----------------------------- Schemas -----------------------------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)
    name: str
    phone: str | None = None
    birth_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    birth_date_approx: bool = False
    turnstile_token: str | None = None


class GoogleIn(BaseModel):
    access_token: str = Field(min_length=10)


class CompleteProfileIn(BaseModel):
    phone: str = Field(min_length=8)
    birthDate: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    birthDateApprox: bool = False


class ProfileIn(BaseModel):
    name: str = Field(min_length=2)
    phone: str | None = None
    birth_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    birth_date_approx: bool | None = None
    notify_channel: str | None = Field(default=None, pattern="^(WHATSAPP|SMS|EMAIL)$")
    notify_channels: list[str] | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    turnstile_token: str | None = None


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str
    password: str = Field(min_length=1)


GENERIC_RESET = {"message": "Si cet e-mail est enregistré, un lien de réinitialisation a été envoyé."}


# ----------------------------- Endpoints -----------------------------
@auth_router.post("/register")
async def register(body: RegisterIn, request: Request, response: Response, background_tasks: BackgroundTasks):
    await verify_turnstile(body.turnstile_token, request.client.host if request.client else None)
    check_password(body.password)
    email = body.email.lower()
    existing = await db.users.find_one({"email": email})
    if existing and existing.get("role") == "patient" and existing.get("walk_in") and not existing.get("claimed_at"):
        await forgot_password(ForgotIn(email=email), background_tasks)
        raise HTTPException(status_code=409, detail="Votre médecin a déjà créé votre dossier avec cette adresse. Nous venons de vous envoyer un e-mail "
                                                    "pour choisir votre mot de passe et en reprendre le contrôle.")
    if existing:
        raise HTTPException(status_code=400, detail="Cet e-mail est déjà utilisé")
    doc = {
        "email": email,
        "password_hash": hash_password(body.password),
        "name": body.name,
        "phone": body.phone,
        "birth_date": body.birth_date,
        "birth_date_approx": body.birth_date_approx,
        "role": "patient",
        "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await db.users.insert_one(doc)
    uid = str(res.inserted_id)
    _set_auth_cookies(response, create_access_token(uid, email, "patient"), create_refresh_token(uid))
    doc["_id"] = res.inserted_id
    from routers.notifications_center import send_verification
    await send_verification(doc)
    return serialize_user(doc)


@auth_router.post("/login")
async def login(body: LoginIn, request: Request, response: Response):
    email = body.email.lower()
    ip = request.client.host if request.client else "unknown"
    identifier = f"{ip}:{email}"
    if await _is_locked(email):
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez dans 15 minutes.")
    if email in DEMO_EMAILS and not demo_enabled(request):
        raise HTTPException(status_code=403, detail="Les comptes de démonstration sont désactivés sur ce site.")
    quick = demo_enabled(request) and (email in DEMO_EMAILS or await db.users.count_documents({"email": email, "demo_tag": "DEMO-ATLA"}))
    if not quick:  # connexion rapide en aperçu uniquement (comptes de démonstration)
        await verify_turnstile(body.turnstile_token, ip)
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user.get("password_hash") or ""):
        await db.login_attempts.insert_one(
            {"identifier": identifier, "email": email, "created_at": datetime.now(timezone.utc).isoformat()}
        )
        if user and await _is_locked(email):
            await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_force": True}})
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect")
    if user.get("account_status") == "BLOCKED":
        raise HTTPException(status_code=403, detail=BLOCKED_MSG)
    if user.get("account_status") in ("REVOKED", "SUSPENDED"):
        raise HTTPException(status_code=403, detail="Accès suspendu par votre médecin." if user.get("role") == "secretary" else "Accès révoqué. Contactez l'administrateur principal.")
    await db.login_attempts.delete_many({"email": email})
    uid = str(user["_id"])
    demo_quick = email in DEMO_EMAILS and demo_enabled(request)  # aperçu uniquement
    if user.get("mfa_enabled") and not demo_quick and not await is_trusted(request, user):
        return await _mfa_challenge(uid)
    from account_delete import reactivate_if_pending
    reactivated = await reactivate_if_pending(user)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    ver = user.get("token_version", 0)
    _set_auth_cookies(response, create_access_token(uid, email, user["role"], ver), create_refresh_token(uid, ver))
    _admin_alert(user, request)
    return {**serialize_user(user), **({"reactivated": True} if reactivated else {})}


class MfaCodeIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class MfaVerifyIn(BaseModel):
    code: str = Field(pattern=r"^(\d{6}|[A-Fa-f0-9]{5}-[A-Fa-f0-9]{5})$")
    mfa_token: str = Field(min_length=20)
    trust_device: bool = False


async def _mfa_challenge(uid: str) -> dict:
    token = _secrets.token_urlsafe(32)
    await db.mfa_challenges.insert_one({"token_hash": hashlib.sha256(token.encode()).hexdigest(), "user_id": uid, "attempts": 0,
                                        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()})
    return {"mfa_required": True, "mfa_token": token}


def _backup_hash(code: str) -> str:
    return hmac.new(os.environ["JWT_SECRET"].encode(), code.strip().lower().encode(), hashlib.sha256).hexdigest()


async def _consume_backup(user: dict, code: str) -> bool:
    h = _backup_hash(code)
    res = await db.users.update_one({"_id": user["_id"], "mfa_backup_codes": h}, {"$pull": {"mfa_backup_codes": h}})
    return res.modified_count == 1


def _match_counter(secret: str, code: str) -> int | None:
    totp = pyotp.TOTP(secret)
    now = datetime.now(timezone.utc)
    for drift in (-1, 0, 1):
        at = now + timedelta(seconds=30 * drift)
        if hmac.compare_digest(totp.at(at), code):
            return totp.timecode(at)
    return None


async def _consume_code(user: dict, secret: str, code: str) -> bool:
    counter = _match_counter(secret, code)
    if counter is None:
        return False
    res = await db.users.update_one(
        {"_id": user["_id"], "$or": [{"mfa_last_counter": {"$exists": False}}, {"mfa_last_counter": {"$lt": counter}}]},
        {"$set": {"mfa_last_counter": counter}})
    return res.modified_count == 1


@auth_router.post("/mfa/setup")
async def mfa_setup(user: dict = Depends(get_current_user)):
    if user.get("mfa_enabled"):
        raise HTTPException(409, "Double authentification déjà activée")
    secret = pyotp.random_base32()
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_secret_pending": encrypt_data(secret)}})
    return {"secret": secret, "otpauth_url": pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=MFA_ISSUER)}


@auth_router.post("/mfa/confirm")
async def mfa_confirm(body: MfaCodeIn, user: dict = Depends(get_current_user)):
    pending = user.get("mfa_secret_pending")
    if not pending:
        raise HTTPException(400, "Aucune activation en cours")
    now = datetime.now(timezone.utc)
    if (user.get("mfa_confirm_lock") or "") > now.isoformat():
        raise HTTPException(429, "Trop d'essais. Réessayez dans 15 minutes.")
    if not await _consume_code(user, decrypt_data(pending), body.code):
        fails = (user.get("mfa_confirm_fails") or 0) + 1
        upd = {"mfa_confirm_fails": 0, "mfa_confirm_lock": (now + timedelta(minutes=15)).isoformat()} if fails >= MAX_ATTEMPTS else {"mfa_confirm_fails": fails}
        await db.users.update_one({"_id": user["_id"]}, {"$set": upd})
        raise HTTPException(429 if fails >= MAX_ATTEMPTS else 400, "Trop d'essais. Réessayez dans 15 minutes." if fails >= MAX_ATTEMPTS else "Code incorrect ou déjà utilisé")
    codes = [f"{c[:5]}-{c[5:]}" for c in (_secrets.token_hex(5) for _ in range(10))]
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_secret": pending, "mfa_enabled": True, "mfa_backup_codes": [_backup_hash(c) for c in codes]},
                                                "$unset": {"mfa_secret_pending": "", "mfa_confirm_fails": "", "mfa_confirm_lock": ""}})
    return {**serialize_user({**user, "mfa_enabled": True}), "backup_codes": codes}


class MfaDisableIn(BaseModel):
    password: str | None = None
    email_code: str | None = Field(default=None, pattern=r"^\d{6}$")


@auth_router.post("/mfa/disable-code")
async def mfa_disable_code(user: dict = Depends(get_current_user)):
    if user.get("role") == "admin":
        raise HTTPException(403, "La double authentification est obligatoire pour l'administrateur.")
    prev = (user.get("mfa_disable_code") or {}).get("sent_at", "")
    if prev > (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat():
        raise HTTPException(429, "Patientez une minute avant de demander un nouveau code.")
    code = f"{_secrets.randbelow(10**6):06d}"
    now = datetime.now(timezone.utc)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_disable_code": {
        "hash": hashlib.sha256(code.encode()).hexdigest(), "attempts": 0, "sent_at": now.isoformat(), "expires_at": (now + timedelta(minutes=10)).isoformat()}}})
    from notify import notify_user
    await notify_user(user, f"Votre code pour désactiver la double authentification DocSoins : {code}. Il est valable 10 minutes. "
                            "Si vous n'êtes pas à l'origine de cette demande, changez votre mot de passe.", subject="Code de sécurité DocSoins")
    return {"sent_to": user.get("email")}


@auth_router.post("/mfa/disable")
async def mfa_disable(body: MfaDisableIn, user: dict = Depends(get_current_user)):
    if user.get("role") == "admin":
        raise HTTPException(403, "La double authentification est obligatoire pour l'administrateur.")
    if not user.get("mfa_enabled"):
        raise HTTPException(409, "La double authentification n'est pas activée")
    if body.password:
        if (user.get("mfa_disable_fails") or 0) >= MAX_ATTEMPTS:
            raise HTTPException(429, "Trop d'essais. Utilisez plutôt un code par e-mail.")
        if not verify_password(body.password, user.get("password_hash") or ""):
            await db.users.update_one({"_id": user["_id"]}, {"$inc": {"mfa_disable_fails": 1}})
            raise HTTPException(401, "Mot de passe incorrect")
    elif body.email_code:
        c = user.get("mfa_disable_code") or {}
        if not c or c["expires_at"] < datetime.now(timezone.utc).isoformat() or c.get("attempts", 0) >= 5:
            raise HTTPException(410, "Code expiré. Demandez un nouveau code.")
        if not hmac.compare_digest(hashlib.sha256(body.email_code.encode()).hexdigest(), c["hash"]):
            await db.users.update_one({"_id": user["_id"]}, {"$inc": {"mfa_disable_code.attempts": 1}})
            raise HTTPException(400, "Code incorrect")
    else:
        raise HTTPException(400, "Saisissez votre mot de passe ou le code reçu par e-mail")
    await db.users.update_one({"_id": user["_id"], "role": {"$ne": "admin"}}, {"$set": {"mfa_enabled": False},
        "$unset": {"mfa_secret": "", "mfa_backup_codes": "", "mfa_disable_code": "", "mfa_disable_fails": "", "mfa_last_counter": "", "step_up_until": ""}})
    await db.trusted_devices.delete_many({"user_id": str(user["_id"])})
    from notify import notify_user
    await notify_user(user, "La double authentification de votre compte DocSoins vient d'être désactivée. "
                            "Si ce n'est pas vous, changez votre mot de passe et contactez contact@docsoins.com.", subject="Double authentification désactivée")
    return serialize_user({**user, "mfa_enabled": False})


@auth_router.post("/mfa/snooze")
async def mfa_snooze(user: dict = Depends(get_current_user)):
    until = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_nudge_until": until}})
    return {"mfa_nudge_until": until}


@auth_router.post("/mfa/verify")
async def mfa_verify(body: MfaVerifyIn, request: Request, response: Response):
    h = hashlib.sha256(body.mfa_token.encode()).hexdigest()
    ch = await db.mfa_challenges.find_one({"token_hash": h})
    if not ch or ch["expires_at"] < datetime.now(timezone.utc).isoformat() or ch["attempts"] >= MAX_ATTEMPTS:
        if ch:
            await db.mfa_challenges.delete_one({"_id": ch["_id"]})
        raise HTTPException(401, "Vérification expirée, reconnectez-vous")
    user = await db.users.find_one({"_id": ObjectId(ch["user_id"])})
    ok = user and user.get("mfa_secret") and (await _consume_code(user, decrypt_data(user["mfa_secret"]), body.code) if body.code.isdigit()
                                              else await _consume_backup(user, body.code))
    if not ok:
        await db.mfa_challenges.update_one({"_id": ch["_id"]}, {"$inc": {"attempts": 1}})
        raise HTTPException(401, "Code incorrect")
    await db.mfa_challenges.delete_one({"_id": ch["_id"]})
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()},
                                                "$unset": {"mfa_force": ""}})
    if body.trust_device:
        await create_trust(response, request, user)
    from account_delete import reactivate_if_pending
    reactivated = await reactivate_if_pending(user)
    uid, ver = str(user["_id"]), user.get("token_version", 0)
    _set_auth_cookies(response, create_access_token(uid, user["email"], user["role"], ver), create_refresh_token(uid, ver))
    _admin_alert(user, request)
    return {**serialize_user(user), **({"reactivated": True} if reactivated else {})}


def _admin_alert(user: dict, request: Request) -> None:
    """E-mail à chaque connexion d'un administrateur (envoi en tâche de fond)."""
    if user.get("role") != "admin":
        return
    import asyncio
    from mailer import deliver
    at = datetime.now(timezone.utc).strftime("%d/%m/%Y à %H h %M")
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "inconnue")
    ua = (request.headers.get("user-agent") or "inconnu")[:140]
    base = os.environ["FRONTEND_URL"].rstrip("/")
    task = asyncio.create_task(deliver(user, "security", "Nouvelle connexion à votre compte administrateur",
                                [f"Connexion le {at} (heure de Conakry).", f"Adresse IP : {ip}", f"Appareil : {ua}",
                                 "Si ce n'est pas vous, changez immédiatement votre mot de passe et déconnectez les appareils."],
                                link=f"{base}/securite", link_label="Sécurité du compte"))
    _ALERTS.add(task)
    task.add_done_callback(_ALERTS.discard)


_ALERTS: set = set()


class SetupLinkIn(BaseModel):
    email: EmailStr


SETUP_SENT = {"message": "Si cette adresse correspond à un compte administrateur, un lien valable 72 h vient d'être envoyé."}


async def send_admin_setup_link(user: dict) -> str:
    from mailer import deliver
    raw = _secrets.token_urlsafe(32)
    hours = 72 if not user.get("password_hash") else 1
    await db.password_reset_tokens.insert_one({"token_hash": hashlib.sha256(raw.encode()).hexdigest(), "user_id": str(user["_id"]), "email": user["email"],
                                               "expires_at": (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat(), "used": False})
    base = os.environ["FRONTEND_URL"].rstrip("/")
    return await deliver(user, "security", "Créez votre mot de passe administrateur",
                         [f"Bonjour {user.get('name', '')},", "Votre compte administrateur DocSoins est prêt. Créez votre mot de passe avec le bouton ci-dessous (lien valable {} heure{}, utilisable une fois).".format(hours, "s" if hours > 1 else ""),
                          "À la première connexion sur /admin/connexion, vous activerez la double authentification Google Authenticator."],
                         link=f"{base}/reset-password?token={raw}&admin=1", link_label="Créer mon mot de passe", in_app=False)


@auth_router.post("/admin/setup-link")
async def admin_setup_link(body: SetupLinkIn, background_tasks: BackgroundTasks):
    email = body.email.lower()
    now = datetime.now(timezone.utc)
    await db.password_reset_requests.insert_one({"email": email, "created_at": now.isoformat()})
    recent = await db.password_reset_requests.count_documents({"email": email, "created_at": {"$gt": (now - timedelta(minutes=15)).isoformat()}})
    user = await db.users.find_one({"email": email, "role": "admin"})
    if user and recent <= 3:
        background_tasks.add_task(send_admin_setup_link, user)
    return SETUP_SENT


async def _google_patient(info: dict) -> dict:
    email = info["email"].lower()
    user = await db.users.find_one({"email": email})
    if user:
        if user.get("role") != "patient":
            raise HTTPException(403, "La connexion Google est réservée aux patients. Utilisez votre e-mail et mot de passe.")
        if user.get("account_status") == "BLOCKED":
            raise HTTPException(403, BLOCKED_MSG)
        if user.get("account_status") in ("REVOKED", "SUSPENDED"):
            raise HTTPException(403, "Accès révoqué. Contactez l'administrateur principal.")
        sync = {"google_sub": info["sub"], "avatar_url": info.get("picture") or user.get("avatar_url")}
        if any(user.get(k) != v for k, v in sync.items()):
            await db.users.update_one({"_id": user["_id"]}, {"$set": sync})
        return {**user, **sync}
    doc = {"email": email, "password_hash": None, "name": info.get("name") or email.split("@")[0],
           "phone": None, "birth_date": None, "role": "patient", "google_sub": info["sub"], "is_profile_incomplete": True,
           "avatar_url": info.get("picture"),
           "token_version": 0, "created_at": datetime.now(timezone.utc).isoformat()}
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


def _issue_patient_session(response: Response, user: dict) -> dict:
    uid = str(user["_id"])
    ver = user.get("token_version", 0)
    access = create_access_token(uid, user["email"], "patient", ver, bool(user.get("is_profile_incomplete")))
    _set_auth_cookies(response, access, create_refresh_token(uid, ver))
    return serialize_user(user)


@auth_router.post("/google")
@v1_auth_router.post("/google/callback")
async def google_login(body: GoogleIn, request: Request, response: Response):
    user = await _google_patient(await verify_google_access_token(body.access_token))
    if user.get("mfa_enabled") and not await is_trusted(request, user):
        return await _mfa_challenge(str(user["_id"]))
    from account_delete import reactivate_if_pending
    reactivated = await reactivate_if_pending(user)
    return {**_issue_patient_session(response, user), **({"reactivated": True} if reactivated else {})}


@auth_router.post("/complete-oauth-profile")
@v1_auth_router.post("/complete-oauth-profile")
async def complete_oauth_profile(body: CompleteProfileIn, response: Response, user: dict = Depends(require_roles("patient"))):
    try:
        born = datetime.strptime(body.birthDate, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(422, "Date de naissance invalide")
    if born >= datetime.now(timezone.utc).date() or born.year < 1900:
        raise HTTPException(422, "Date de naissance invalide")
    updates = {"phone": "+224" + guinea_local(body.phone), "birth_date": body.birthDate, "birth_date_approx": body.birthDateApprox, "is_profile_incomplete": False}
    await db.users.update_one({"_id": user["_id"]}, {"$set": updates})
    return _issue_patient_session(response, {**user, **updates})


@auth_router.post("/logout")
async def logout(response: Response, user: dict = Depends(get_current_user)):
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    return {"message": "Déconnecté"}


@auth_router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return serialize_user(user)


@auth_router.patch("/me")
async def update_me(body: ProfileIn, user: dict = Depends(get_current_user)):
    data = body.model_dump(exclude_unset=True, exclude={"notify_channel"} if body.notify_channel is None else None)
    if body.notify_channels is not None:
        # Seuls les canaux activés dans l'admin sont acceptés ; l'e-mail reste le canal de secours.
        from settings_store import get_notif_settings
        n = await get_notif_settings()
        allowed = {k.upper() for k, c in n["channels"].items() if c["enabled"]}
        chosen = [c for c in dict.fromkeys(x.upper() for x in body.notify_channels) if c in allowed] or ["EMAIL"]
        data["notify_channels"] = chosen
        data["notify_channel"] = next((c for c in chosen if c != "EMAIL"), "EMAIL")
    await db.users.update_one({"_id": user["_id"]}, {"$set": data})
    if "phone" in data and data["phone"] != user.get("phone"):
        await reset_security(user["_id"])
    return serialize_user(await db.users.find_one({"_id": user["_id"]}))


@auth_router.post("/refresh")
async def refresh(request: Request, response: Response):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status_code=401, detail="Pas de jeton de rafraîchissement")
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Type de jeton invalide")
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        if not user or payload.get("ver", 0) != user.get("token_version", 0):
            raise HTTPException(status_code=401, detail="Session expirée")
        if user.get("account_status") == "BLOCKED":
            raise HTTPException(status_code=403, detail=BLOCKED_MSG)
        if user.get("account_status") in ("REVOKED", "SUSPENDED"):
            raise HTTPException(status_code=403, detail="Accès révoqué")
        assert_not_idle(user, PRO_ROLES)
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Jeton invalide")
    uid = str(user["_id"])
    ver = user.get("token_version", 0)
    now = datetime.now(timezone.utc)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": now.isoformat()}})
    # Session prolongée tant que l'utilisateur est actif : nouveaux jetons d'accès et de rafraîchissement.
    _set_auth_cookies(response, create_access_token(uid, user["email"], user["role"], ver), create_refresh_token(uid, ver))
    from trusted_device import IDLE_HOURS
    ends = now + (timedelta(hours=IDLE_HOURS) if user.get("role") in PRO_ROLES else timedelta(days=7))
    return {**serialize_user(user), "session_expires_at": ends.isoformat()}


@auth_router.post("/forgot-password")
async def forgot_password(body: ForgotIn, background_tasks: BackgroundTasks):
    email = body.email.lower()
    now = datetime.now(timezone.utc)
    await db.password_reset_requests.insert_one({"email": email, "created_at": now.isoformat()})
    since = (now - timedelta(minutes=15)).isoformat()
    recent = await db.password_reset_requests.count_documents({"email": email, "created_at": {"$gt": since}})
    if recent > 5:
        return GENERIC_RESET
    user = await db.users.find_one({"email": email})
    if not user:
        return GENERIC_RESET
    raw = _secrets.token_urlsafe(32)
    await db.password_reset_tokens.insert_one({
        "token_hash": hashlib.sha256(raw.encode()).hexdigest(),
        "user_id": str(user["_id"]),
        "email": email,
        "expires_at": (now + timedelta(hours=1)).isoformat(),
        "used": False,
    })
    background_tasks.add_task(send_password_reset_email, user["email"], raw)
    return GENERIC_RESET


@auth_router.post("/reset-password")
async def reset_password(body: ResetIn):
    now = datetime.now(timezone.utc).isoformat()
    h = hashlib.sha256(body.token.encode()).hexdigest()
    pre = await db.password_reset_tokens.find_one({"token_hash": h}, {"user_id": 1})
    pre_user = await db.users.find_one({"_id": ObjectId(pre["user_id"])}, {"login_phone": 1}) if pre and ObjectId.is_valid(pre.get("user_id", "")) else None
    if pre_user and pre_user.get("login_phone"):
        from routers.phone_auth import check_pw
        check_pw(body.password)  # même règle qu'à l'inscription par téléphone
    else:
        check_password(body.password)
    claimed = await db.password_reset_tokens.find_one_and_update(
        {"token_hash": h, "used": False, "expires_at": {"$gt": now}},
        {"$set": {"used": True}},
    )
    if not claimed:
        raise HTTPException(status_code=400, detail="Lien invalide ou expiré")
    await db.users.update_one(
        {"_id": ObjectId(claimed["user_id"])},
        {"$set": {"password_hash": hash_password(body.password),
                  "password_changed_at": datetime.now(timezone.utc).isoformat()}, "$inc": {"token_version": 1}},
    )
    await db.password_reset_tokens.delete_many({"user_id": claimed["user_id"], "used": False})
    owner = await db.users.find_one({"_id": ObjectId(claimed["user_id"])})
    if owner and owner.get("walk_in") and not owner.get("claimed_at"):
        from routers.claim import take_control
        await take_control(owner)
    await reset_security(ObjectId(claimed["user_id"]))
    await db.login_attempts.delete_many({"email": claimed["email"]})
    if owner and owner.get("login_phone"):
        await db.login_attempts.delete_many({"email": f"phone:{owner['login_phone']}"})
    await db.users.update_one({"_id": ObjectId(claimed["user_id"])}, {"$unset": {"must_change_password": ""}})
    return {"message": "Mot de passe réinitialisé avec succès"}
