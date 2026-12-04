"""Journal d'audit SecOps des actions de l'équipe administrative (append-only)."""
import os
import uuid

from bson import ObjectId
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from database import db
from auth import get_current_user

ACTION_TYPES = ("ADD_TEAM", "REVOKE_TEAM", "APPROVE_DOCTOR", "CHANGE_PASSWORD", "SECRETARIAT_OPTION", "PLAN_UPDATE", "ONMG_REMINDER",
                "PATIENT_SEARCH", "SEARCH_LIMIT", "SECONDARY_APPROVE", "SECONDARY_REMOVE",
                "SUBSCRIPTION_ADMIN", "ACCOUNT_BLOCK", "ACCOUNT_UNBLOCK", "ACCOUNT_DELETE",
                "CLINIC_MODE", "CLINIC_CREATE", "CLINIC_INVITE", "CLINIC_BILLING", "CLINIC_SEATS")

router = APIRouter(prefix="/api/v1/admin", tags=["admin-audit"])


async def log_admin_action(actor_id: str, action_type: str, target_id: str | None, details: str, **extra) -> None:
    if action_type not in ACTION_TYPES:
        raise ValueError(f"action_type inconnu : {action_type}")
    await db.admin_audit_logs.insert_one({
        "id": str(uuid.uuid4()), "actor_id": actor_id, "action_type": action_type,
        "target_id": target_id, "details": details, "created_at": datetime.now(timezone.utc).isoformat(), **extra,
    })


async def require_root_super_admin(user: dict = Depends(get_current_user)) -> dict:
    member = await db.admin_users.find_one({"user_id": str(user["_id"])}, {"role": 1, "is_active": 1})
    root = os.environ["ADMIN_EMAIL"].lower()
    if (user.get("role") != "admin" or user.get("email", "").lower() != root
            or not member or member.get("role") != "SUPER_ADMIN" or not member.get("is_active")):
        raise HTTPException(403, "Accès réservé au Super Administrateur racine")
    return user


@router.get("/audit-logs")
async def audit_logs(limit: int = Query(200, ge=1, le=500), user: dict = Depends(require_root_super_admin)):
    logs = await db.admin_audit_logs.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    actors = await db.admin_users.find({"user_id": {"$in": list({entry["actor_id"] for entry in logs})}},
                                       {"_id": 0, "user_id": 1, "email": 1, "first_name": 1, "last_name": 1}).to_list(500)
    by_id = {a["user_id"]: a for a in actors}
    tids = list({e["target_id"] for e in logs if e.get("target_id")})
    names = {d["id"]: d.get("name") for d in await db.doctors.find({"id": {"$in": tids}}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    oids = [ObjectId(t) for t in tids if ObjectId.is_valid(t)]
    names.update({str(u["_id"]): u.get("name") for u in await db.users.find({"_id": {"$in": oids}}, {"name": 1}).to_list(1000)})
    for entry in logs:
        a = by_id.get(entry["actor_id"], {})
        entry["actor_email"] = a.get("email")
        entry["actor_name"] = " ".join(filter(None, [a.get("first_name"), a.get("last_name")])) or None
        entry["target_name"] = names.get(entry.get("target_id"))
    return {"items": logs}
