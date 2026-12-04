"""Paramètres globaux & feature flags (déploiement progressif)."""
from database import db

PAYMENT_KEYS = ("CASH", "ORANGE_MONEY", "MTN_MOMO", "PAYCARD", "ORABANK", "SOUTRA_MONEY", "KULU", "CARD")
NOTIF_DEFAULTS = {
    "channels": {"email": {"enabled": True, "provider": "Brevo", "daily_quota": 300},
                 "sms": {"enabled": False, "provider": "", "daily_quota": 100},
                 "whatsapp": {"enabled": False, "provider": "", "daily_quota": 100}},
    "usages": {"confirmation": True, "reminder": True, "cancellation": True, "documents": True},
}

DEFAULT_SETTINGS = {
    "_id": "global",
    "video_teleconsultation_enabled": False,   # Téléconsultation vidéo, désactivée par défaut
    "online_payment_enabled": False,           # Paiement en ligne en amont du RDV, désactivé par défaut
    "low_bandwidth_default": True,
    "payment_methods_active": {k: k == "CASH" for k in PAYMENT_KEYS},
    "subscription_methods": {"ORANGE_MONEY": True, "MTN_MOMO": True},
    "clinic_trial_days": 60,                   # Durée de l'essai gratuit Clinique (jours)
    "subscription_payments_enabled": False,    # Paiements en ligne (forfaits et consultations), éteint par défaut
    "app_store_url": "", "play_store_url": "",
}


async def get_notif_settings() -> dict:
    s = (await get_settings()).get("notifications") or {}
    return {"channels": {k: {**v, **(s.get("channels", {}).get(k) or {})} for k, v in NOTIF_DEFAULTS["channels"].items()},
            "usages": {**NOTIF_DEFAULTS["usages"], **(s.get("usages") or {})}}


async def usage_enabled(usage: str, doctor_id: str | None = None) -> bool:
    n = await get_notif_settings()
    if not (n["channels"]["email"]["enabled"] and n["usages"].get(usage, True)):
        return False
    if doctor_id:
        d = await db.doctors.find_one({"id": doctor_id}, {"notif_disabled": 1})
        return not (d or {}).get("notif_disabled")
    return True


async def get_settings() -> dict:
    s = await db.app_settings.find_one({"_id": "global"})
    if not s:
        await db.app_settings.insert_one(dict(DEFAULT_SETTINGS))
        s = dict(DEFAULT_SETTINGS)
    return s
