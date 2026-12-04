"""Réglages, quotas et contrôle serveur des fonctions IA (assistant de compte rendu, dictée IA, futur pré-triage)."""
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from database import db

FEATURES = {"assistant": "Assistant de rédaction des comptes rendus (dictée automatique incluse)", "triage": "Pré-triage des patients (à venir)"}
KINDS = {"dictee": "Dictée automatique", "compte_rendu": "Compte rendu", "resume_patient": "Résumé patient", "lettre_orientation": "Lettre d'orientation",
         "certificat": "Certificat", "rapport_suivi": "Rapport de suivi", "suivi": "Suggestion de contrôle"}
DEFAULTS = {"enabled": False, "default_quota": 50, "credits_per_document": 0.05,
            "features": {"assistant": {"enabled": True}, "triage": {"enabled": False}},
            "plan_required": None}
QUOTA_REACHED = "Quota mensuel atteint. Contactez l'administrateur pour l'augmenter."
TERMS_REQUIRED = "AI_TERMS_REQUIRED"


def month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


async def get_settings() -> dict:
    doc = await db.ai_settings.find_one({"_id": "global"}, {"_id": 0}) or {}
    return {**DEFAULTS, **doc, "features": {**DEFAULTS["features"], **doc.get("features", {})}}


async def doctor_state(user: dict, feature: str = "assistant") -> dict:
    s = await get_settings()
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1, "ai": 1}) or {}
    ai = d.get("ai") or {}
    quota = ai["quota"] if ai.get("quota") is not None else s["default_quota"]
    used = await db.ai_usage.count_documents({"doctor_user_id": str(user["_id"]), "month": month_key()})
    enabled = bool(s["enabled"] and s["features"].get(feature, {}).get("enabled") and ai.get("enabled"))
    return {"available": enabled, "used": used, "quota": quota, "warning": enabled and used >= 0.8 * quota,
            "paused": enabled and used >= quota, "terms_accepted": bool(user.get("ai_terms_accepted_at")), "doctor_id": d.get("id")}


async def ai_guard(user: dict, feature: str = "assistant") -> dict:
    st = await doctor_state(user, feature)
    if not st["available"]:
        raise HTTPException(403, "Assistant de rédaction non activé pour votre compte")
    if st["paused"]:
        raise HTTPException(429, QUOTA_REACHED)
    if not st["terms_accepted"]:
        raise HTTPException(403, TERMS_REQUIRED)
    return st


async def record_use(user: dict, kind: str, state: dict) -> None:
    """Journal d'usage : jamais de contenu médical ni de nom de patient."""
    s = await get_settings()
    now = datetime.now(timezone.utc)
    await db.ai_usage.insert_one({"id": str(uuid.uuid4()), "doctor_user_id": str(user["_id"]), "doctor_id": state.get("doctor_id"),
                                  "doctor_name": user.get("name"), "kind": kind, "at": now.isoformat(),
                                  "day": now.strftime("%Y-%m-%d"), "month": now.strftime("%Y-%m"),
                                  "est_credits": s["credits_per_document"]})
