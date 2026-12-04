"""Accès au dossier : complet (accord du patient, code, urgence, dossier géré par le médecin) ou limité (rendez-vous)."""
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import HTTPException

from database import db

NO_LINK = "Aucun lien de soin avec ce patient : accès au dossier refusé."
NEED_FULL = "Accès limité : demandez l'accord du patient (code à 6 chiffres) pour voir le reste de son dossier."
SKIP_STATUS = ("CANCELLED", "RESCHEDULED")


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def doctor_profile_id(user: dict) -> str | None:
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"id": 1})
    return d["id"] if d else None


async def _managed(patient_id: str, uid: str, did: str | None) -> bool:
    """Patient sans compte créé par le médecin (ou pour lui) : il gère ce dossier tant que le patient ne l'a pas repris."""
    if not ObjectId.is_valid(patient_id):
        return False
    p = await db.users.find_one({"_id": ObjectId(patient_id), "role": "patient"},
                                {"walk_in": 1, "created_by": 1, "managed_doctor_id": 1, "claimed_at": 1})
    return bool(p and p.get("walk_in") and not p.get("claimed_at")
                and (p.get("created_by") == uid or (did and p.get("managed_doctor_id") == did)))


async def care_basis(user: dict, patient_id: str) -> dict | None:
    uid = str(user["_id"])
    did = await doctor_profile_id(user)
    if did:
        from consent import apply_consents
        await apply_consents(patient_id, did)
        sh = await db.record_shares.find_one({"patient_id": patient_id, "doctor_id": did, "active": True})
        if sh and sh.get("expires_at") and sh["expires_at"] < _now().isoformat():
            sh = None
        if sh:
            return {"level": "full", "basis": sh.get("basis") or "share", "reason": sh.get("reason")}
    em = await db.emergency_access.find_one({"patient_id": patient_id, "doctor_user_id": uid, "revoked_at": {"$exists": False},
                                             "expires_at": {"$gt": _now().isoformat()}}, sort=[("expires_at", -1)])
    if em:
        return {"level": "full", "basis": "emergency", "reason": em["reason"]}
    if await _managed(patient_id, uid, did):
        return {"level": "full", "basis": "managed"}
    if did and await db.appointments.find_one({"doctor_id": did, "patient_id": patient_id, "status": {"$nin": list(SKIP_STATUS)}}, {"_id": 1}):
        return {"level": "limited", "basis": "appointment"}
    return None


async def log_access(user: dict, patient_id: str, basis: dict, what: str = "Dossier médical") -> None:
    since = (_now() - timedelta(minutes=60)).isoformat()
    if await db.record_access_log.find_one({"patient_id": patient_id, "doctor_user_id": str(user["_id"]), "basis": basis["basis"],
                                            "what": what, "at": {"$gt": since}}):
        return
    await db.record_access_log.insert_one({"patient_id": patient_id, "doctor_user_id": str(user["_id"]),
                                           "doctor_name": user.get("name"), "basis": basis["basis"], "what": what,
                                           "reason": basis.get("reason"), "at": _now().isoformat()})


async def assert_care(user: dict, patient_id: str, log: bool = True, full: bool = False, what: str = "Dossier médical") -> dict:
    """Patient : son dossier. Médecin : accès complet ou limité selon la base. Tous les autres rôles (admin compris) : refus."""
    if user["role"] == "patient" and str(user["_id"]) == patient_id:
        return {"level": "owner", "basis": "owner"}
    if user["role"] != "doctor":
        raise HTTPException(403, "Le contenu médical est réservé au patient et aux médecins qu'il autorise.")
    from bson import ObjectId as _Oid
    if _Oid.is_valid(patient_id) and await db.users.find_one({"_id": _Oid(patient_id), "account_status": "DELETION_PENDING"}, {"_id": 1}):
        raise HTTPException(403, "Ce compte patient est désactivé.")
    basis = await care_basis(user, patient_id)
    if not basis:
        raise HTTPException(403, NO_LINK)
    if full and basis["level"] != "full":
        raise HTTPException(403, NEED_FULL)
    if log:
        await log_access(user, patient_id, basis, what)
    return basis
