"""Verrou d'abonnement SaaS des professionnels (médecins + secrétaires rattachés)."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from database import db

PLANS = {
    "INDEPENDANT": {"name": "Praticien Indépendant", "price_gnf": 100000, "description": "Pour un médecin, un infirmier ou une sage-femme qui exerce seul",
                    "practitioners": 1, "secretariat": "addon", "secretary_seats": 1, "addon_price_gnf": 50000, "ai_quota": 0, "clinic_access": False},
    "CABINET": {"name": "Cabinet & Spécialiste", "price_gnf": 250000, "description": "Pour un cabinet avec secrétariat",
                 "practitioners": 1, "secretariat": "included", "secretary_seats": 2, "addon_price_gnf": 0, "ai_quota": 50, "clinic_access": False},
    "CLINIQUE": {"name": "Clinique & Centre Médical", "price_gnf": 600000, "description": "Pour plusieurs praticiens",
                  "practitioners": 10, "secretariat": "included", "secretary_seats": 10, "addon_price_gnf": 0, "ai_quota": 200, "clinic_access": True},
}
PLAN_FIELDS = tuple(PLANS["CABINET"].keys())


async def get_plans() -> dict:
    """Formules modifiables par l'admin (valeurs par défaut ci-dessus)."""
    saved = await db.plan_settings.find_one({"_id": "plans"}) or {}
    return {k: {**v, **(saved.get(k) or {})} for k, v in PLANS.items()}
TRIAL_DAYS = 60
PERIOD_DAYS = 30
LOCKED_ROLES = ("doctor", "secretary")
CLINIC_PREFIXES = ("/api/clinic/", "/api/documents", "/api/prescriptions/")
EXEMPT_PREFIXES = ("/api/auth", "/api/v1/auth", "/api/v1/subscriptions", "/api/v1/secretariat", "/api/clinic/trial")


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def owner_ids(user: dict) -> list[str]:
    """Comptes dont dépend l'accès : le médecin lui-même, ou les médecins de la clinique de la secrétaire."""
    if user.get("role") == "doctor":
        return [str(user["_id"])]
    if not user.get("clinic_id"):
        return []
    docs = await db.doctors.find({"clinic_id": user["clinic_id"]}, {"user_id": 1}).to_list(200)
    return [d["user_id"] for d in docs if d.get("user_id")]


async def ensure_subscription(user_id: str) -> dict:
    sub = await db.subscriptions.find_one({"user_id": user_id}, {"_id": 0})
    if sub:
        return sub
    now = _now()
    from settings_store import get_settings
    days = int((await get_settings()).get("trial_days", TRIAL_DAYS))
    sub = {"user_id": user_id, "plan_name": "ESSAI", "status": "TRIAL", "price_gnf": 0,
           "expires_at": (now + timedelta(days=days)).isoformat(),
           "created_at": now.isoformat(), "updated_at": now.isoformat()}
    await db.subscriptions.update_one({"user_id": user_id}, {"$setOnInsert": sub}, upsert=True)
    return await db.subscriptions.find_one({"user_id": user_id}, {"_id": 0})


async def is_active(sub: dict) -> bool:
    if sub["status"] != "EXPIRED" and datetime.fromisoformat(sub["expires_at"]) > _now():
        return True
    if sub["status"] != "EXPIRED":
        await db.subscriptions.update_one({"user_id": sub["user_id"]}, {"$set": {"status": "EXPIRED", "updated_at": _now().isoformat()}})
        sub["status"] = "EXPIRED"
    return False


async def assert_subscription(user: dict, path: str) -> None:
    if user.get("role") not in LOCKED_ROLES or path.startswith(EXEMPT_PREFIXES):
        return
    if path.startswith(CLINIC_PREFIXES) and await _clinic_covered(user):
        return  # membre d'une clinique : couvert par l'abonnement de la clinique, contrôlé par _principal
    if user.get("role") == "secretary" and user.get("team_owner_id"):
        from secretariat import secretariat_state, sync_owner
        if not (await secretariat_state(user["team_owner_id"]))["active"]:
            await sync_owner(user["team_owner_id"])
            raise HTTPException(402, "Accès secrétariat suspendu : le forfait ou l'option Secrétariat du cabinet n'est plus actif. Vos données sont conservées.")
        return
    owners = await owner_ids(user)
    if not owners:
        raise HTTPException(402, "Accès restreint : aucun forfait actif associé à ce profil professionnel.")
    for uid in owners:
        if await is_active(await ensure_subscription(uid)):
            return
    raise HTTPException(402, "Accès restreint : votre abonnement mensuel DocSoins a expiré. Veuillez régulariser votre situation.")


async def assert_bookable(doctor: dict) -> None:
    """Abonnement suspendu ou compte bloqué par l'admin : plus de nouveaux rendez-vous (lecture conservée)."""
    if doctor.get("admin_hidden"):
        raise HTTPException(403, "Ce médecin ne prend pas de nouveaux rendez-vous pour le moment.")
    sub = await db.subscriptions.find_one({"user_id": doctor.get("user_id")}, {"status": 1})
    if sub and sub.get("status") == "SUSPENDED":
        raise HTTPException(403, "Abonnement suspendu : nouveaux rendez-vous impossibles pour le moment.")


async def _clinic_covered(user: dict) -> bool:
    from routers.clinic_mode import billing_state
    for m in await db.clinic_members.find({"user_id": str(user["_id"]), "status": "ACTIVE"}, {"clinic_id": 1}).to_list(20):
        c = await db.clinic_tenants.find_one({"id": m["clinic_id"], "status": "ACTIVE"}, {"_id": 0})
        if c and (await billing_state(c))["state"] != "none":
            return True
    return False


async def activate(user_id: str, plan_name: str, months: int = 1, clinic: dict | None = None) -> dict:
    sub = await ensure_subscription(user_id)
    current = datetime.fromisoformat(sub["expires_at"])
    start = current if sub["status"] == "ACTIVE" and current > _now() else _now()
    updates = {"plan_name": plan_name, "status": "ACTIVE", "price_gnf": (await get_plans())[plan_name]["price_gnf"],
               "expires_at": (start + timedelta(days=PERIOD_DAYS * months)).isoformat(), "updated_at": _now().isoformat()}
    await db.subscriptions.update_one({"user_id": user_id}, {"$set": updates})
    if (await get_plans())[plan_name].get("clinic_access"):
        from routers.clinic_mode import ensure_owner_clinic
        await ensure_owner_clinic(user_id, clinic)
    return {**sub, **updates}
