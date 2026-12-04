"""Patient sans compte créé par un médecin : le patient en reprend le contrôle en créant son compte (même e-mail ou même téléphone)."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from database import db
from auth import require_roles, _issue_patient_session
from notify import notify_user
from routers.care import grant

router = APIRouter(prefix="/api/patients/claim", tags=["claim"])
MOVE = ("appointments", "prescriptions", "medical_reports", "invoices", "record_shares", "record_access_log", "care_codes",
        "walkin_codes", "emergency_access", "consultations", "reviews", "waitlist")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(code: str, wid: str) -> str:
    return hashlib.sha256(f"claim:{wid}:{code}".encode()).hexdigest()


async def _manager(walkin: dict) -> dict | None:
    q = {"id": walkin["managed_doctor_id"]} if walkin.get("managed_doctor_id") else {"user_id": walkin.get("created_by")}
    return await db.doctors.find_one(q, {"_id": 0, "id": 1, "name": 1, "user_id": 1})


async def take_control(walkin: dict) -> None:
    """Le patient devient propriétaire du dossier ; le médecin qui l'avait créé garde un accès qu'il peut retirer."""
    d = await _manager(walkin)
    if d:
        await grant(str(walkin["_id"]), d["id"], "created")
    await db.users.update_one({"_id": walkin["_id"]}, {"$set": {"walk_in": False, "claimed_at": _now()}})


async def _candidate(user: dict) -> dict | None:
    if user.get("signup_method") == "phone":
        return None  # numéro non vérifié : rattachement seulement au cabinet
    digits = re.sub(r"\D", "", user.get("phone") or "")[-9:]
    if len(digits) < 8:
        return None
    return await db.users.find_one({"role": "patient", "walk_in": True, "claimed_at": {"$exists": False}, "_id": {"$ne": user["_id"]},
                                    "phone": {"$regex": r"\D*".join(digits) + r"\D*$"}})


@router.get("")
async def candidate(user: dict = Depends(require_roles("patient"))):
    w = await _candidate(user)
    d = await _manager(w) if w else None
    return {"candidate": {"doctor_name": d["name"], "created_at": w.get("created_at")} if w and d else None}


@router.post("/request")
async def request_claim(user: dict = Depends(require_roles("patient"))):
    w = await _candidate(user)
    d = await _manager(w) if w else None
    if not d:
        raise HTTPException(404, "Aucun dossier à rattacher")
    doctor_user = await db.users.find_one({"_id": __import__("bson").ObjectId(d["user_id"])}) if d.get("user_id") else None
    if not doctor_user:
        raise HTTPException(404, "Médecin introuvable")
    code = f"{secrets.randbelow(1_000_000):06d}"
    wid = str(w["_id"])
    await db.claim_codes.update_many({"walkin_id": wid, "used": False}, {"$set": {"used": True}})
    await db.claim_codes.insert_one({"walkin_id": wid, "account_id": str(user["_id"]), "code_hash": _hash(code, wid), "attempts": 0,
                                     "used": False, "created_at": _now(),
                                     "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()})
    await notify_user(doctor_user, f"DocSoins : {user.get('name')} souhaite rattacher à son compte le dossier que vous avez créé pour "
                                   f"{w.get('name')}. Vérifiez son identité au cabinet, puis donnez-lui ce code : {code} (valable 24 h).",
                      subject="Rattachement d'un dossier patient")
    return {"doctor_name": d["name"]}


class ClaimIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/verify")
async def verify_claim(body: ClaimIn, response: Response, user: dict = Depends(require_roles("patient"))):
    w = await _candidate(user)
    rec = await db.claim_codes.find_one({"walkin_id": str(w["_id"]) if w else "-", "account_id": str(user["_id"]), "used": False,
                                         "expires_at": {"$gt": _now()}}, sort=[("created_at", -1)])
    if not w or not rec:
        raise HTTPException(400, "Aucun code valide : demandez un nouveau code.")
    if rec["attempts"] >= 5:
        raise HTTPException(429, "Trop d'essais : demandez un nouveau code.")
    if not hmac.compare_digest(rec["code_hash"], _hash(body.code, str(w["_id"]))):
        await db.claim_codes.update_one({"_id": rec["_id"]}, {"$inc": {"attempts": 1}})
        raise HTTPException(400, "Code incorrect.")
    await db.claim_codes.update_one({"_id": rec["_id"]}, {"$set": {"used": True}})
    await merge_into(w, user)
    merged = await db.users.find_one({"_id": w["_id"]})
    return _issue_patient_session(response, merged)


async def merge_into(w: dict, user: dict) -> None:
    """Fusionne le compte en ligne dans le dossier créé au cabinet (après vérification d'identité)."""
    wid, aid = str(w["_id"]), str(user["_id"])
    for coll in MOVE:
        await db[coll].update_many({"patient_id": aid}, {"$set": {"patient_id": wid}})
    own = await db.patient_records.find_one({"patient_id": aid})
    if own and await db.patient_records.find_one({"patient_id": wid}, {"_id": 1}):
        await db.patient_records.update_one({"patient_id": wid}, {"$push": {"clinical_notes": {"$each": own.get("clinical_notes", [])},
                                                                       "vitals_history": {"$each": own.get("vitals_history", [])}}})
        await db.patient_records.delete_one({"_id": own["_id"]})
    elif own:
        await db.patient_records.update_one({"_id": own["_id"]}, {"$set": {"patient_id": wid}})
    keep = {k: user[k] for k in ("email", "password_hash", "google_sub", "avatar_url", "email_verified", "notify_channel", "phone", "name",
                                 "login_phone", "signup_method", "phone_verified", "mfa_enabled", "mfa_secret", "mfa_backup_codes") if user.get(k)}
    await db.users.delete_one({"_id": user["_id"]})
    await db.users.update_one({"_id": w["_id"]}, {"$set": {**keep, "token_version": (w.get("token_version") or 0) + 1}})
    await take_control(w)
