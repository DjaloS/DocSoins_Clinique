"""Accord du patient (partage, code à 6 chiffres), accès d'urgence, retrait et historique des consultations du dossier."""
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
from care import log_access, doctor_profile_id, SKIP_STATUS
from notify import notify_user

router = APIRouter(prefix="/api/care", tags=["care"])
CODE_MINUTES = 15
MAX_ATTEMPTS = 5
MAX_CODES = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(patient_id: str, code: str) -> str:
    return hashlib.sha256(f"care:{patient_id}:{code}".encode()).hexdigest()


def has_real_email(u: dict) -> bool:
    return bool(u.get("email")) and not u["email"].endswith("@sans-email.guidoc")


async def _patient(patient_id: str) -> dict:
    try:
        p = await db.users.find_one({"_id": ObjectId(patient_id), "role": "patient"})
    except (InvalidId, TypeError):
        p = None
    if not p:
        raise HTTPException(404, "Patient introuvable")
    return p


async def grant(patient_id: str, doctor_id: str, basis: str) -> None:
    await db.record_shares.update_one({"patient_id": patient_id, "doctor_id": doctor_id},
                                      {"$set": {"active": True, "basis": basis, "created_at": _now()}, "$unset": {"revoked_at": ""}},
                                      upsert=True)


class EmergencyIn(BaseModel):
    patient_id: str
    reason: str = Field(min_length=10, max_length=500)


@router.post("/emergency")
async def emergency(body: EmergencyIn, user: dict = Depends(require_roles("doctor"))):
    patient = await _patient(body.patient_id)
    reason = body.reason.strip()
    if len(reason) < 10:
        raise HTTPException(422, "Motif obligatoire (10 caractères minimum)")
    if not await doctor_profile_id(user):
        raise HTTPException(403, "Profil médecin introuvable")
    expires = datetime.now(timezone.utc) + timedelta(hours=24)
    await db.emergency_access.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id, "doctor_user_id": str(user["_id"]),
                                          "doctor_name": user.get("name"), "reason": reason, "created_at": _now(),
                                          "expires_at": expires.isoformat()})
    await log_access(user, body.patient_id, {"basis": "emergency", "reason": reason}, "Accès d'urgence ouvert")
    await notify_user(patient, f"DocSoins : {user.get('name')} a ouvert un accès d'urgence à votre dossier médical pour 24 h. "
                               f"Motif : {reason}. Vous pouvez retirer cet accès dans « Qui peut voir mon dossier ».",
                      subject="Accès d'urgence à votre dossier")
    return {"expires_at": expires.isoformat()}


class CodeReqIn(BaseModel):
    patient_id: str


@router.post("/code/request")
async def request_code(body: CodeReqIn, user: dict = Depends(require_roles("doctor"))):
    patient = await _patient(body.patient_id)
    if not await doctor_profile_id(user):
        raise HTTPException(403, "Profil médecin introuvable")
    if not has_real_email(patient):
        raise HTTPException(400, "Ce patient n'a pas d'adresse e-mail : il peut vous partager son dossier depuis son espace, ou utilisez l'accès d'urgence.")
    since = (datetime.now(timezone.utc) - timedelta(minutes=CODE_MINUTES)).isoformat()
    if await db.care_codes.count_documents({"patient_id": body.patient_id, "doctor_user_id": str(user["_id"]), "created_at": {"$gt": since}}) >= MAX_CODES:
        raise HTTPException(429, "Trop de codes demandés : patientez quelques minutes.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=CODE_MINUTES)
    await db.care_codes.update_many({"patient_id": body.patient_id, "doctor_user_id": str(user["_id"]), "used": False}, {"$set": {"used": True}})
    await db.care_codes.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id, "doctor_user_id": str(user["_id"]),
                                    "code_hash": _hash(body.patient_id, code), "attempts": 0, "used": False,
                                    "created_at": _now(), "expires_at": expires.isoformat()})
    res = await notify_user(patient, f"DocSoins : {user.get('name')} demande l'accès à votre dossier médical. Si vous êtes d'accord, "
                                     f"donnez-lui ce code : {code}. Valable {CODE_MINUTES} min. Ne le communiquez à personne d'autre.",
                            subject="Code d'accès à votre dossier")
    return {"expires_at": expires.isoformat(), "email_sent": res.get("email")}


class CodeVerifyIn(CodeReqIn):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/code/verify")
async def verify_code(body: CodeVerifyIn, user: dict = Depends(require_roles("doctor"))):
    patient = await _patient(body.patient_id)
    rec = await db.care_codes.find_one({"patient_id": body.patient_id, "doctor_user_id": str(user["_id"]), "used": False,
                                        "expires_at": {"$gt": _now()}}, sort=[("created_at", -1)])
    if not rec:
        raise HTTPException(400, "Aucun code valide : demandez un nouveau code.")
    if rec["attempts"] >= MAX_ATTEMPTS:
        raise HTTPException(429, "Trop d'essais : demandez un nouveau code.")
    if not hmac.compare_digest(rec["code_hash"], _hash(body.patient_id, body.code)):
        await db.care_codes.update_one({"id": rec["id"]}, {"$inc": {"attempts": 1}})
        raise HTTPException(400, "Code incorrect.")
    await db.care_codes.update_one({"id": rec["id"]}, {"$set": {"used": True, "used_at": _now()}})
    await grant(body.patient_id, await doctor_profile_id(user), "code")
    await log_access(user, body.patient_id, {"basis": "code"}, "Accès accordé par code")
    await notify_user(patient, f"DocSoins : {user.get('name')} a désormais accès à votre dossier médical (code validé). "
                               "Vous pouvez retirer cet accès à tout moment dans « Qui peut voir mon dossier ».",
                      subject="Accès à votre dossier accordé")
    return {"level": "full", "basis": "code"}


async def access_list(patient_id: str) -> list[dict]:
    now = _now()
    shares = await db.record_shares.find({"patient_id": patient_id, "active": True}, {"_id": 0}).to_list(200)
    ems = await db.emergency_access.find({"patient_id": patient_id, "revoked_at": {"$exists": False}, "expires_at": {"$gt": now}},
                                         {"_id": 0}).to_list(200)
    appt_ids = await db.appointments.distinct("doctor_id", {"patient_id": patient_id, "status": {"$nin": list(SKIP_STATUS)}})
    docs = await db.doctors.find({"$or": [{"id": {"$in": [s["doctor_id"] for s in shares] + appt_ids}},
                                          {"user_id": {"$in": [e["doctor_user_id"] for e in ems]}}]},
                                 {"_id": 0, "id": 1, "user_id": 1, "name": 1, "specialty": 1}).to_list(500)
    by_id, by_user = {d["id"]: d for d in docs}, {d.get("user_id"): d for d in docs}
    items, full = [], set()
    for s in shares:
        d = by_id.get(s["doctor_id"], {})
        full.add(s["doctor_id"])
        items.append({"doctor_id": s["doctor_id"], "doctor_name": d.get("name"), "specialty": d.get("specialty"),
                      "basis": s.get("basis") or "share", "since": s.get("created_at"), "level": "full", "revocable": True})
    for e in ems:
        d = by_user.get(e["doctor_user_id"], {})
        if not d:
            continue
        full.add(d["id"])
        items.append({"doctor_id": d["id"], "doctor_name": d.get("name"), "specialty": d.get("specialty"), "basis": "emergency",
                      "reason": e["reason"], "since": e["created_at"], "expires_at": e["expires_at"], "level": "full", "revocable": True})
    for did in appt_ids:
        if did in full or did not in by_id:
            continue
        d = by_id[did]
        pend = await db.appointments.find_one({"patient_id": patient_id, "doctor_id": did, "record_consent": {"$exists": True},
                                               "record_consent.applied": {"$ne": True}, "status": {"$nin": list(SKIP_STATUS)}},
                                              {"_id": 0, "date": 1, "created_at": 1}, sort=[("date", 1)])
        if pend:
            # Accord donné à la réservation : accès complet le jour du rendez-vous.
            due = pend["date"] <= _now()[:10]
            items.append({"doctor_id": did, "doctor_name": d.get("name"), "specialty": d.get("specialty"), "basis": "appointment",
                          "since": pend.get("created_at"), "level": "full" if due else "pending", "consent_from": pend["date"], "revocable": True})
            continue
        first = await db.appointments.find_one({"patient_id": patient_id, "doctor_id": did, "status": {"$nin": list(SKIP_STATUS)}},
                                               {"_id": 0, "created_at": 1}, sort=[("created_at", 1)]) or {}
        items.append({"doctor_id": did, "doctor_name": d.get("name"), "specialty": d.get("specialty"), "basis": "appointment",
                      "since": first.get("created_at"), "level": "limited", "revocable": False})
    return items


class ShareIn(BaseModel):
    doctor_id: str


@router.get("/consent-state")
async def get_consent_state(doctor_id: str, patient_id: str | None = None, user: dict = Depends(require_roles("patient", "doctor", "secretary"))):
    """Faut-il proposer la case d'accord ? Oui si le patient a un dossier et que ce médecin n'y a pas encore accès."""
    from consent import consent_state
    if user["role"] == "patient":
        patient_id = str(user["_id"])
    else:
        from cabinet import assert_cabinet
        if user["role"] == "doctor" and doctor_id == "me":
            doctor_id = await doctor_profile_id(user)
        await assert_cabinet(user, doctor_id)
        if not patient_id:
            raise HTTPException(400, "Patient manquant")
    st = await consent_state(patient_id, doctor_id)
    if user["role"] != "patient":
        st.pop("default_checked", None)
    return st


@router.get("/shares")
async def list_shares(user: dict = Depends(require_roles("patient"))):
    return {"items": await access_list(str(user["_id"]))}


@router.post("/shares")
async def share(body: ShareIn, user: dict = Depends(require_roles("patient"))):
    d = await db.doctors.find_one({"id": body.doctor_id}, {"_id": 0, "name": 1})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    await grant(str(user["_id"]), body.doctor_id, "share")
    return {"items": await access_list(str(user["_id"]))}


@router.delete("/shares/{doctor_id}")
async def unshare(doctor_id: str, user: dict = Depends(require_roles("patient"))):
    pid, now = str(user["_id"]), _now()
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "name": 1, "user_id": 1})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    r1 = await db.record_shares.update_many({"patient_id": pid, "doctor_id": doctor_id, "active": True},
                                            {"$set": {"active": False, "revoked_at": now}})
    # Un accord donné à la réservation mais pas encore appliqué est aussi retiré : il ne rouvrira pas l'accès le jour J.
    await db.appointments.update_many({"patient_id": pid, "doctor_id": doctor_id, "record_consent": {"$exists": True},
                                       "record_consent.applied": {"$ne": True}},
                                      {"$set": {"record_consent.applied": True, "record_consent.withdrawn_at": now}})
    r2 = await db.emergency_access.update_many({"patient_id": pid, "doctor_user_id": d.get("user_id"), "revoked_at": {"$exists": False},
                                                "expires_at": {"$gt": now}}, {"$set": {"revoked_at": now, "expires_at": now}})
    if r1.modified_count or r2.modified_count:
        await db.record_access_log.insert_one({"patient_id": pid, "doctor_user_id": d.get("user_id"), "doctor_name": d["name"],
                                               "basis": "revoked", "what": "Accès retiré par vous", "reason": None, "at": now})
        await notify_user(user, f"DocSoins : vous avez retiré l'accès de {d['name']} à votre dossier médical. "
                                "Le retrait est effectif immédiatement. Ce médecin garde seulement ce qu'il a lui-même écrit.",
                          subject="Accès à votre dossier retiré")
    return {"items": await access_list(pid)}


@router.get("/access-log")
async def access_log(user: dict = Depends(require_roles("patient"))):
    items = await db.record_access_log.find({"patient_id": str(user["_id"])}, {"_id": 0, "patient_id": 0, "doctor_user_id": 0}
                                            ).sort("at", -1).to_list(300)
    return {"items": items}
