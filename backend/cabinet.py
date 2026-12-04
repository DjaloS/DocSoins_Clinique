"""Cloisonnement par cabinet : un membre du personnel n'accède qu'aux médecins de sa structure."""
from fastapi import HTTPException

from database import db

FORBIDDEN = "Ce médecin n'appartient pas à votre cabinet"
INACTIVE = ("PENDING", "REJECTED", "SUSPENDED")
ONMG_REQUIRED = "Ajoutez votre n° d'Ordre dans Mon profil pour signer."


async def assert_onmg(user: dict):
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "onmg_number": 1}) or {}
    if not (d.get("onmg_number") or "").strip():
        raise HTTPException(409, ONMG_REQUIRED)


async def assert_active_doctor(user: dict):
    if user["role"] != "doctor":
        return
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "status": 1})
    if d is None or d.get("status") in INACTIVE:
        raise HTTPException(403, "Compte suspendu par l'administrateur" if (d or {}).get("status") == "SUSPENDED"
                            else "Compte en attente de validation par l'administrateur")


async def cabinet_doctor_ids(user: dict) -> list[str] | None:
    """None = accès plateforme (admin) ; sinon liste des doctor_id autorisés."""
    if user["role"] == "admin":
        return None
    if user["role"] == "doctor":
        d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1, "status": 1})
        return [d["id"]] if d and d.get("status") not in INACTIVE else []
    if not user.get("clinic_id"):
        return []
    return [d["id"] async for d in db.doctors.find({"clinic_id": user["clinic_id"]}, {"_id": 0, "id": 1})]


async def assert_cabinet(user: dict, doctor_id: str):
    ids = await cabinet_doctor_ids(user)
    if ids is not None and doctor_id not in ids:
        raise HTTPException(403, FORBIDDEN)


async def scope_doctor_filter(user: dict, doctor_id: str | None) -> dict:
    """Filtre Mongo sur doctor_id, restreint au cabinet de l'utilisateur."""
    if doctor_id:
        await assert_cabinet(user, doctor_id)
        return {"doctor_id": doctor_id}
    ids = await cabinet_doctor_ids(user)
    return {} if ids is None else {"doctor_id": {"$in": ids}}
