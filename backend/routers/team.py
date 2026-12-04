"""Gestion de l'équipe administrative, réservée au Super Admin."""
import secrets
import string
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from trusted_device import reset_security

from database import db
from auth import get_current_user, hash_password, verify_password, _set_auth_cookies, create_access_token, create_refresh_token
from password_policy import check_password
from routers.audit import log_admin_action

SUPER_ADMIN, ADMIN_STAFF = "SUPER_ADMIN", "ADMIN_STAFF"
ADMIN_ROLES = (SUPER_ADMIN, ADMIN_STAFF)

router = APIRouter(prefix="/api/v1/admin/team", tags=["admin-team"])


async def require_super_admin(user: dict = Depends(get_current_user)) -> dict:
    member = await db.admin_users.find_one({"user_id": str(user["_id"])})
    if user.get("role") != "admin" or not member or member.get("role") != SUPER_ADMIN or not member.get("is_active"):
        raise HTTPException(status_code=403, detail="Réservé à l'administrateur principal")
    return user


def _temp_password() -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%&*?"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(14))
        if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd) and any(not c.isalnum() for c in pwd)):
            return pwd


def _public(m: dict) -> dict:
    return {k: m.get(k) for k in ("id", "first_name", "last_name", "email", "role", "is_active", "created_at", "revoked_at")}


async def ensure_super_admin(user_id: str, email: str):
    await db.admin_users.update_one(
        {"user_id": user_id},
        {"$set": {"role": SUPER_ADMIN, "is_active": True, "email": email},
         "$setOnInsert": {"id": user_id, "first_name": "Super", "last_name": "Admin",
                          "created_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )
    await db.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"admin_role": SUPER_ADMIN}})


class MemberIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=60)
    last_name: str = Field(min_length=1, max_length=60)
    email: EmailStr


@router.get("")
async def list_team(user: dict = Depends(require_super_admin)):
    items = await db.admin_users.find({}, {"_id": 0}).sort("created_at", 1).to_list(500)
    return {"items": [_public(m) for m in items]}


@router.post("")
async def add_member(body: MemberIn, user: dict = Depends(require_super_admin)):
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Cet e-mail est déjà utilisé")
    temp = _temp_password()
    now = datetime.now(timezone.utc).isoformat()
    res = await db.users.insert_one({
        "email": email, "password_hash": hash_password(temp),
        "name": f"{body.first_name.strip()} {body.last_name.strip()}", "role": "admin",
        "admin_role": ADMIN_STAFF, "token_version": 0, "created_at": now,
    })
    uid = str(res.inserted_id)
    member = {"id": uid, "user_id": uid, "first_name": body.first_name.strip(), "last_name": body.last_name.strip(),
              "email": email, "role": ADMIN_STAFF, "is_active": True, "created_at": now, "created_by": str(user["_id"])}
    await db.admin_users.insert_one(dict(member))
    await log_admin_action(str(user["_id"]), "ADD_TEAM", uid, f"Ajout du membre ADMIN_STAFF {member['first_name']} {member['last_name']} ({email})")
    return {**_public(member), "temporary_password": temp}


class StatusIn(BaseModel):
    is_active: bool


@router.patch("/{member_id}/status")
async def set_status(member_id: str, body: StatusIn, user: dict = Depends(require_super_admin)):
    member = await db.admin_users.find_one({"id": member_id})
    if not member:
        raise HTTPException(404, "Membre introuvable")
    if member["role"] == SUPER_ADMIN:
        raise HTTPException(400, "Le compte de l'administrateur principal ne peut pas être révoqué")
    if body.is_active:
        raise HTTPException(400, "La révocation est définitive : réactivation impossible")
    if not member.get("is_active"):
        return _public(member)
    now = datetime.now(timezone.utc).isoformat()
    await db.admin_users.update_one({"id": member_id}, {"$set": {"is_active": False, "revoked_at": now,
                                                                "revoked_by": str(user["_id"])}})
    await db.users.update_one({"_id": ObjectId(member["user_id"])},
                              {"$set": {"account_status": "REVOKED"}, "$inc": {"token_version": 1}})
    await log_admin_action(str(user["_id"]), "REVOKE_TEAM", member["user_id"], f"Révocation définitive de {member.get('first_name', '')} {member.get('last_name', '')} ({member['email']})")
    return _public(await db.admin_users.find_one({"id": member_id}))


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/super-admin/password")
async def change_super_admin_password(body: PasswordIn, response: Response, user: dict = Depends(require_super_admin)):
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    check_password(body.new_password)
    if body.current_password == body.new_password:
        raise HTTPException(400, "Le nouveau mot de passe doit être différent de l'actuel")
    ver = user.get("token_version", 0) + 1
    await db.users.update_one({"_id": user["_id"]}, {"$set": {
        "password_hash": hash_password(body.new_password),
        "password_changed_at": datetime.now(timezone.utc).isoformat(), "token_version": ver}})
    await log_admin_action(str(user["_id"]), "CHANGE_PASSWORD", str(user["_id"]), "Changement du mot de passe administrateur (sessions précédentes invalidées)")
    await reset_security(user["_id"])
    uid = str(user["_id"])
    _set_auth_cookies(response, create_access_token(uid, user["email"], user["role"], ver), create_refresh_token(uid, ver))
    return {"message": "Mot de passe administrateur mis à jour"}
