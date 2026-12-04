"""Option Secrétariat : état effectif (option admin + forfait à jour), suspension automatique et journal d'équipe."""
import os
import uuid
from datetime import datetime, timezone

from bson import ObjectId

from database import db
from mailer import deliver
from subscription_lock import ensure_subscription, get_plans, is_active

REASONS = {"OPTION_OFF": "option Secrétariat non activée", "OUT_OF_DATES": "en dehors des dates d'activation",
           "SUBSCRIPTION_EXPIRED": "forfait expiré"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def secretariat_state(owner_id: str) -> dict:
    sub = await ensure_subscription(owner_id)
    sub_ok = await is_active(sub)
    plan = (await get_plans()).get(sub["plan_name"]) or {}
    opt = await db.secretariat_options.find_one({"owner_id": owner_id}, {"_id": 0}) or {}
    enabled = opt["enabled"] if "enabled" in opt else plan.get("secretariat") == "included"
    today = _now().date().isoformat()
    in_dates = (not opt.get("start_date") or opt["start_date"] <= today) and (not opt.get("end_date") or opt["end_date"] >= today)
    plans = await get_plans()
    upgrade = next((p.get("name") for p in plans.values() if p.get("secretariat") == "included"), None)
    reason = "OPTION_OFF" if not enabled else "OUT_OF_DATES" if not in_dates else None if sub_ok else "SUBSCRIPTION_EXPIRED"
    return {"active": reason is None, "enabled": enabled, "reason": reason, "reason_label": REASONS.get(reason),
            "seats": max(int(opt.get("seats") or 0), int(plan.get("secretary_seats") or 0) if plan.get("secretariat") == "included" else 0, 1), "plan_name": sub["plan_name"],
            "plan_label": plan.get("name") or sub["plan_name"], "plan_seats": int(plan.get("secretary_seats") or 0), "upgrade_plan": upgrade,
            "plan_mode": plan.get("secretariat", "none"), "addon_price_gnf": plan.get("addon_price_gnf", 0),
            "start_date": opt.get("start_date"), "end_date": opt.get("end_date"), "subscription_active": sub_ok,
            "expires_at": sub["expires_at"], "custom": bool(opt)}


async def team_log(owner_id: str, actor: str, action: str) -> None:
    await db.team_log.insert_one({"id": str(uuid.uuid4()), "owner_id": owner_id, "at": _now().isoformat(), "actor": actor, "action": action})


async def sync_owner(owner_id: str) -> bool:
    """Suspend (sans rien supprimer) ou rétablit les secrétaires selon l'état de l'option. True si une suspension vient d'avoir lieu."""
    st = await secretariat_state(owner_id)
    q = {"role": "secretary", "team_owner_id": owner_id, "account_status": {"$ne": "REVOKED"}}
    if st["active"]:
        res = await db.users.update_many({**q, "team_suspended_at": {"$exists": True}}, {"$unset": {"team_suspended_at": ""}})
        if res.modified_count:
            await team_log(owner_id, "Système", "Accès du secrétariat rétabli")
        return False
    res = await db.users.update_many({**q, "team_suspended_at": {"$exists": False}}, {"$set": {"team_suspended_at": _now().isoformat()}})
    if not res.modified_count:
        return False
    await team_log(owner_id, "Système", f"Accès du secrétariat suspendu ({st['reason_label']}). Données conservées.")
    doctor = await db.users.find_one({"_id": ObjectId(owner_id)}) if ObjectId.is_valid(owner_id) else None
    if doctor:
        base = os.environ["FRONTEND_URL"].rstrip("/")
        await deliver(doctor, "subscription", "Accès de votre secrétariat suspendu",
                      [f"L'accès de vos secrétaires à DocSoins est suspendu : {st['reason_label']}.",
                       "Aucune donnée n'a été supprimée. L'accès sera rétabli automatiquement dès la régularisation."],
                      link=f"{base}/medecin?v=forfait", link_label="Voir mon forfait")
    return True


async def sync_all() -> int:
    owners = await db.users.distinct("team_owner_id", {"role": "secretary", "team_owner_id": {"$ne": None}})
    return sum([await sync_owner(o) for o in owners if o])
