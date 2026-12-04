"""Accueil sans rendez-vous : RDV « Sans rendez-vous » (statut Arrivé) créé à l'accueil, preuve de présence par code."""
import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from cabinet import assert_active_doctor, assert_cabinet
from notify import notify_user
from routers.patients import PatientIn, insert_patient, _public, reject_existing
from security import encrypt_json, decrypt_json

router = APIRouter(prefix="/api/walkin", tags=["walkin"])
ROLES = ("doctor", "secretary")
CODE_MINUTES = 10
MAX_ATTEMPTS = 5
MAX_CODES = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(patient_id: str, code: str) -> str:
    return hashlib.sha256(f"{patient_id}:{code}".encode()).hexdigest()


async def _doctor(user: dict, doctor_id: str | None) -> dict:
    if user["role"] == "doctor":
        await assert_active_doctor(user)
        d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0})
    else:
        if not doctor_id:
            raise HTTPException(400, "Choisissez le médecin")
        await assert_cabinet(user, doctor_id)
        d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    from subscription_lock import assert_bookable
    await assert_bookable(d)
    return d


async def _patient(patient_id: str) -> dict:
    try:
        p = await db.users.find_one({"_id": ObjectId(patient_id), "role": "patient"})
    except (InvalidId, TypeError):
        p = None
    if not p:
        raise HTTPException(404, "Patient introuvable")
    return dict(p)


async def _create_walkin(doctor: dict, patient: dict, user: dict) -> dict:
    now = _now()
    pid = str(patient["_id"])
    today = now.strftime("%Y-%m-%d")
    same = await db.appointments.find_one({"doctor_id": doctor["id"], "patient_id": pid, "date": today,
                                           "type": "WALK_IN", "status": "ARRIVED"}, {"_id": 0})
    if same:
        return same
    appt = {
        "id": str(uuid.uuid4()), "slot_id": None, "type": "WALK_IN",
        "doctor_id": doctor["id"], "doctor_name": doctor["name"],
        "patient_id": pid, "patient_name": patient["name"], "patient_phone": patient.get("phone"),
        "date": today, "start_time": now.strftime("%H:%M"), "end_time": None,
        "mode": "IN_PERSON", "reason": "Sans rendez-vous", "status": "ARRIVED",
        "online_payment_required": False, "fee_gnf": doctor.get("consultation_fee_gnf", 0),
        "payment_status": "PENDING", "invoice_id": None, "booked_by": user["role"],
        "created_at": now.isoformat(), "arrived_at": now.isoformat(),
    }
    await db.appointments.insert_one(dict(appt))
    await db.record_access_log.insert_one({"patient_id": pid, "doctor_user_id": doctor.get("user_id"),
                                           "doctor_name": doctor["name"], "basis": "walk_in", "reason": None,
                                           "at": now.isoformat()})
    return appt


def _out(user: dict, patient: dict, appt: dict) -> dict:
    from routers.appointments import sec_view
    return {"patient": _public(patient), "appointment": sec_view(appt) if user["role"] == "secretary" else appt}


class WalkInNewIn(PatientIn):
    doctor_id: str | None = None


@router.post("/new")
async def new_patient(body: WalkInNewIn, user: dict = Depends(require_roles(*ROLES))):
    doctor = await _doctor(user, body.doctor_id)
    await reject_existing(user, body.phone, body.email, "PHONE_EXISTS")
    patient = await insert_patient(body, user, doctor["id"])
    return _out(user, patient, await _create_walkin(doctor, patient, user))


class CodeIn(BaseModel):
    patient_id: str
    doctor_id: str | None = None


@router.post("/code")
async def send_code(body: CodeIn, user: dict = Depends(require_roles(*ROLES))):
    doctor = await _doctor(user, body.doctor_id)
    patient = await _patient(body.patient_id)
    since = (_now() - timedelta(minutes=CODE_MINUTES)).isoformat()
    if await db.walkin_codes.count_documents({"patient_id": body.patient_id, "created_at": {"$gt": since}}) >= MAX_CODES:
        raise HTTPException(429, "Trop de codes envoyés : patientez quelques minutes.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = _now() + timedelta(minutes=CODE_MINUTES)
    await db.walkin_codes.update_many({"patient_id": body.patient_id, "doctor_id": doctor["id"], "used": False},
                                      {"$set": {"used": True, "replaced": True}})
    await db.walkin_codes.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id, "doctor_id": doctor["id"],
                                      "doctor_name": doctor["name"], "code_hash": _hash(body.patient_id, code),
                                      "code_enc": encrypt_json({"code": code}), "attempts": 0, "used": False,
                                      "created_by": str(user["_id"]), "created_at": _now().isoformat(),
                                      "expires_at": expires.isoformat()})
    res = await notify_user(patient, f"DocSoins : votre code de présence pour la consultation avec {doctor['name']} est {code}. "
                                     f"Valable {CODE_MINUTES} min. Donnez-le uniquement à l'accueil du cabinet.",
                            subject="Code de présence")
    return {"expires_at": expires.isoformat(), "delivery": res.get("phone"), "has_phone": bool(patient.get("phone"))}


class VerifyIn(CodeIn):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/verify")
async def verify_code(body: VerifyIn, user: dict = Depends(require_roles(*ROLES))):
    doctor = await _doctor(user, body.doctor_id)
    patient = await _patient(body.patient_id)
    rec = await db.walkin_codes.find_one({"patient_id": body.patient_id, "doctor_id": doctor["id"], "used": False,
                                          "expires_at": {"$gt": _now().isoformat()}}, sort=[("created_at", -1)])
    if not rec:
        raise HTTPException(400, "Aucun code valide : envoyez un nouveau code.")
    if rec["attempts"] >= MAX_ATTEMPTS:
        raise HTTPException(429, "Trop d'essais : envoyez un nouveau code.")
    if not hmac.compare_digest(rec["code_hash"], _hash(body.patient_id, body.code)):
        await db.walkin_codes.update_one({"id": rec["id"]}, {"$inc": {"attempts": 1}})
        left = MAX_ATTEMPTS - rec["attempts"] - 1
        raise HTTPException(400, f"Code incorrect ({left} essai{'s' if left > 1 else ''} restant{'s' if left > 1 else ''}).")
    await db.walkin_codes.update_one({"id": rec["id"]}, {"$set": {"used": True, "used_at": _now().isoformat()}})
    return _out(user, patient, await _create_walkin(doctor, patient, user))


class OralIn(CodeIn):
    oral_consent: bool


@router.post("/oral")
async def oral_walkin(body: OralIn, user: dict = Depends(require_roles(*ROLES))):
    """Patient déjà connu, présent à l'accueil : accord oral coché (nom, date et heure enregistrés), arrivée enregistrée."""
    if not body.oral_consent:
        raise HTTPException(400, "Cochez l'accord oral du patient, ou utilisez le code par e-mail.")
    from consent import consent_state, consent_entry, open_access
    doctor = await _doctor(user, body.doctor_id)
    patient = await _patient(body.patient_id)
    needed = (await consent_state(body.patient_id, doctor["id"]))["show"]
    appt = await _create_walkin(doctor, patient, user)
    if not needed:
        return _out(user, patient, appt)
    entry = {**consent_entry("oral", user), "applied": True}
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"record_consent": entry}})
    await open_access(body.patient_id, doctor["id"], "oral", appt["date"])
    return _out(user, patient, {**appt, "record_consent": entry})


@router.post("/emergency")
async def emergency_walkin(body: CodeIn, user: dict = Depends(require_roles("doctor"))):
    """Patient sans téléphone : après l'accès d'urgence (motif journalisé), le médecin enregistre l'arrivée."""
    doctor = await _doctor(user, None)
    patient = await _patient(body.patient_id)
    if not await db.emergency_access.find_one({"patient_id": body.patient_id, "doctor_user_id": str(user["_id"]),
                                               "expires_at": {"$gt": _now().isoformat()}}, {"_id": 1}):
        raise HTTPException(403, "Ouvrez d'abord l'accès d'urgence (motif obligatoire).")
    return _out(user, patient, await _create_walkin(doctor, patient, user))


@router.get("/my-code")
async def my_code(user: dict = Depends(require_roles("patient"))):
    rows = await db.walkin_codes.find({"patient_id": str(user["_id"]), "used": False,
                                       "expires_at": {"$gt": _now().isoformat()}}).sort("created_at", -1).to_list(5)
    return {"items": [{"code": (decrypt_json(r["code_enc"]) or {}).get("code"), "doctor_name": r["doctor_name"],
                       "expires_at": r["expires_at"]} for r in rows]}
