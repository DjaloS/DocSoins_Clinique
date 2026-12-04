"""Dossier Médical Partagé (DMP) : chaque champ médical chiffré séparément (AES-256-GCM) au repos."""
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, require_roles
from care import assert_care
from cabinet import assert_active_doctor
from security import encrypt_json, decrypt_json

router = APIRouter(prefix="/api/records", tags=["records"])

EMPTY = {"allergies": [], "no_known_allergy": False, "antecedents": "", "treatments": "", "blood_type": None, "vitals": {},
         "pregnant": False, "due_date": None, "breastfeeding": False}
FIELDS = tuple(EMPTY)
NOTE_FIELDS = ("note", "diagnosis", "motif", "icd10")
LIMITED_FIELDS = ("allergies", "no_known_allergy")
NONE_WORDS = {"aucune", "aucun", "néant", "neant", "ras", "non", "rien", "-"}


def clean_allergies(items) -> tuple[list, bool]:
    """Retire « aucune », « RAS »… : renvoie (vraies allergies, au moins un mot « aucune » trouvé)."""
    items = [str(a).strip() for a in (items or []) if str(a).strip()]
    real = [a for a in items if a.lower().strip(" .") not in NONE_WORDS]
    return real, len(real) < len(items)


class VitalSigns(BaseModel):
    tension: str | None = None
    pouls: str | None = None
    temperature: str | None = None
    poids: str | None = None
    taille: str | None = None
    glycemie: str | None = None
    spo2: str | None = None
    perimetre_cranien: str | None = None
    freq_resp: str | None = None


class RecordIn(BaseModel):
    patient_id: str
    allergies: list[str] = []
    no_known_allergy: bool = False
    antecedents: str = ""
    blood_type: str | None = None
    treatments: str = ""
    vitals: VitalSigns = VitalSigns()
    pregnant: bool = False
    due_date: str | None = Field(default=None, max_length=10)
    breastfeeding: bool = False


class ClinicalNoteIn(BaseModel):
    patient_id: str
    note: str = ""
    diagnosis: str = ""
    motif: str = ""
    icd10: str = Field(default="", max_length=200)
    client_ref: str | None = Field(default=None, max_length=64)


def enc_fields(d: dict) -> dict:
    return {k: encrypt_json(v) for k, v in d.items()}


def dec_fields(enc: dict | None, keys=None) -> dict:
    return {k: decrypt_json(v) for k, v in (enc or {}).items() if keys is None or k in keys}


def visible_record(doc: dict | None, acc: dict, uid: str) -> dict:
    """Accès complet : tout. Accès limité (rendez-vous) : allergies + ce que le médecin a lui-même écrit."""
    doc = doc or {}
    full = acc["level"] in ("full", "owner")
    data = {**EMPTY, **dec_fields(doc.get("fields"), None if full else LIMITED_FIELDS)}
    data["allergies"], none = clean_allergies(data.get("allergies"))
    data["no_known_allergy"] = not data["allergies"] and (bool(data.get("no_known_allergy")) or none)
    notes = [{"id": n["id"], "date": n["date"], "doctor_name": n.get("doctor_name"), "version": n.get("version") or 1,
              "modified_at": n.get("modified_at"), "client_ref": n.get("client_ref"), "consultation_id": n.get("consultation_id"), **dec_fields(n.get("fields"))}
             for n in doc.get("clinical_notes", []) if full or n.get("doctor_user_id") == uid]
    history = [{"date": v["date"], **(decrypt_json(v["encrypted"]) or {})} for v in doc.get("vitals_history", [])[-60:]
               if full or v.get("by") == uid]
    return {"id": doc.get("id"), "patient_id": doc.get("patient_id"), "patient_name": doc.get("patient_name"),
            "encryption": "AES-256-GCM (par champ)", **data, "clinical_notes": notes, "vitals_history": history,
            "updated_at": doc.get("updated_at"), "access": acc["level"], "access_basis": acc["basis"], "limited": acc["level"] == "limited"}


@router.get("/{patient_id}")
async def get_record(patient_id: str, user: dict = Depends(get_current_user)):
    acc = await assert_care(user, patient_id, log=user["role"] == "doctor", what="Dossier médical")
    doc = await db.patient_records.find_one({"patient_id": patient_id})
    patient = await db.users.find_one({"_id": ObjectId(patient_id)}, {"name": 1, "birth_date": 1, "sex": 1}) if ObjectId.is_valid(patient_id) else None
    out = visible_record(doc, acc, str(user["_id"]))
    out.update(patient_id=patient_id, patient_name=out["patient_name"] or (patient or {}).get("name"),
               patient_birth_date=(patient or {}).get("birth_date"), sex=(patient or {}).get("sex"), exists=bool(doc))
    if acc["level"] == "limited":
        a = await db.appointments.find_one({"patient_id": patient_id, "doctor_id": (await db.doctors.find_one({"user_id": str(user["_id"])}, {"id": 1}))["id"]},
                                           {"_id": 0, "reason": 1}, sort=[("date", -1)])
        out["motif"] = (a or {}).get("reason")
    return out


@router.put("")
async def upsert_record(body: RecordIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    acc = await assert_care(user, body.patient_id, log=False)
    return await save_record(body, acc, user)


async def save_record(body: RecordIn, acc: dict, user: dict, history: bool = True) -> dict:
    """Accès limité : seules les allergies et les constantes prises par ce médecin sont modifiables, le reste est conservé."""
    uid = str(user["_id"])
    now = datetime.now(timezone.utc).isoformat()
    existing = await db.patient_records.find_one({"patient_id": body.patient_id})
    prev = {**EMPTY, **dec_fields((existing or {}).get("fields"))}
    vitals = {k: v for k, v in body.vitals.model_dump().items() if v not in (None, "")}
    real, none = clean_allergies(body.allergies)
    body.allergies, body.no_known_allergy = real, (body.no_known_allergy or none) and not real
    if acc["level"] == "full":
        payload = {"allergies": body.allergies, "no_known_allergy": body.no_known_allergy and not body.allergies, "antecedents": body.antecedents, "treatments": body.treatments, "blood_type": body.blood_type,
                   "vitals": body.vitals.model_dump(), "pregnant": body.pregnant, "due_date": body.due_date if body.pregnant else None,
                   "breastfeeding": body.breastfeeding}
    else:
        payload = {**prev, "allergies": body.allergies, "no_known_allergy": body.no_known_allergy and not body.allergies, "vitals": body.vitals.model_dump() if vitals else prev["vitals"]}
    entry = {"date": now, "by": uid, "encrypted": encrypt_json(vitals)} if history and vitals and payload["vitals"] != prev.get("vitals") else None
    changes = {k: {"old": prev.get(k), "new": payload.get(k)} for k in payload if k != "vitals" and prev.get(k) != payload.get(k)}
    if changes:
        await db.record_history.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id, "at": now, "by": uid,
                                            "by_name": user.get("name"), "fields": sorted(changes), "enc": encrypt_json(changes)})
    if existing:
        update = {"$set": {"fields": enc_fields(payload), "updated_at": now}}
        if entry:
            update["$push"] = {"vitals_history": entry}
        await db.patient_records.update_one({"patient_id": body.patient_id}, update)
    else:
        patient = await db.users.find_one({"_id": ObjectId(body.patient_id)}) if ObjectId.is_valid(body.patient_id) else None
        await db.patient_records.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id,
                                             "patient_name": (patient or {}).get("name"), "fields": enc_fields(payload),
                                             "clinical_notes": [], "vitals_history": [entry] if entry else [], "updated_at": now})
    return visible_record(await db.patient_records.find_one({"patient_id": body.patient_id}), acc, uid)


class AllergyOverrideIn(BaseModel):
    patient_id: str
    drug: str = Field(min_length=1, max_length=200)
    family: str = Field(default="", max_length=80)
    allergy: str = Field(default="", max_length=200)
    reason: str = Field(min_length=3, max_length=500)


@router.post("/allergy-override")
async def allergy_override(body: AllergyOverrideIn, user: dict = Depends(require_roles("doctor"))):
    """Médicament ajouté malgré une allergie connue : motif noté dans le dossier et dans l'historique."""
    await assert_active_doctor(user)
    acc = await assert_care(user, body.patient_id, log=False)
    now = datetime.now(timezone.utc).isoformat()
    text = f"Prescrit malgré l'allergie « {body.allergy} » : {body.drug}{f' (famille des {body.family})' if body.family else ''}. Motif : {body.reason}"
    await db.record_history.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id, "at": now, "by": str(user["_id"]),
                                        "by_name": user.get("name"), "fields": ["allergy_override"],
                                        "enc": encrypt_json({"allergy_override": {"old": None, "new": text}})})
    await push_note(ClinicalNoteIn(patient_id=body.patient_id, note=text, client_ref=f"ovr-{uuid.uuid4().hex[:20]}"), user, acc)
    return {"ok": True}



@router.post("/note")
async def add_note(body: ClinicalNoteIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    acc = await assert_care(user, body.patient_id, log=False)
    return await push_note(body, user, acc)


async def push_note(body: ClinicalNoteIn, user: dict, acc: dict) -> dict:
    uid = str(user["_id"])
    if body.client_ref and await db.patient_records.find_one({"patient_id": body.patient_id, "clinical_notes.client_ref": body.client_ref}):
        return visible_record(await db.patient_records.find_one({"patient_id": body.patient_id}), acc, uid)
    note = {"id": str(uuid.uuid4()), "client_ref": body.client_ref, "date": datetime.now(timezone.utc).isoformat(),
            "doctor_name": user["name"], "doctor_user_id": uid, "fields": enc_fields({k: getattr(body, k) for k in NOTE_FIELDS})}
    if not await db.patient_records.find_one({"patient_id": body.patient_id}, {"_id": 1}):
        patient = await db.users.find_one({"_id": ObjectId(body.patient_id)}) if ObjectId.is_valid(body.patient_id) else None
        await db.patient_records.insert_one({"id": str(uuid.uuid4()), "patient_id": body.patient_id, "patient_name": (patient or {}).get("name"),
                                             "fields": enc_fields(EMPTY), "clinical_notes": [note], "vitals_history": [], "updated_at": note["date"]})
    else:
        await db.patient_records.update_one({"patient_id": body.patient_id},
                                            {"$push": {"clinical_notes": note}, "$set": {"updated_at": note["date"]}})
    return visible_record(await db.patient_records.find_one({"patient_id": body.patient_id}), acc, uid)


async def fix_none_allergies() -> int:
    """« aucune », « RAS »… enregistrés comme allergie : devient « Aucune allergie connue ». Idempotent."""
    n = 0
    async for d in db.patient_records.find({"fields.allergies": {"$exists": True}}, {"fields.allergies": 1}):
        al = decrypt_json(d["fields"]["allergies"]) or []
        real, none = clean_allergies(al)
        if none or real != al:
            upd = {"fields.allergies": encrypt_json(real)}
            if not real:
                upd["fields.no_known_allergy"] = encrypt_json(True)
            await db.patient_records.update_one({"_id": d["_id"]}, {"$set": upd})
            n += 1
    return n



async def migrate_records() -> int:
    """Ancien format (un bloc chiffré par dossier / par note) → un chiffrement par champ. Idempotent, sans perte."""
    names: dict = {}
    async for u in db.users.find({"role": "doctor"}, {"name": 1}):
        names.setdefault(u.get("name"), str(u["_id"]))
    n = 0
    async for doc in db.patient_records.find({"$or": [{"encrypted_data": {"$exists": True}}, {"clinical_notes.encrypted_note": {"$exists": True}}]}):
        upd: dict = {}
        if doc.get("encrypted_data"):
            old = decrypt_json(doc["encrypted_data"]) or {}
            upd["fields"] = enc_fields({**EMPTY, **{k: old[k] for k in FIELDS if k in old}})
        notes = []
        for note in doc.get("clinical_notes", []):
            if "encrypted_note" in note:
                dec = decrypt_json(note["encrypted_note"]) or {}
                note = {k: v for k, v in note.items() if k != "encrypted_note"}
                note["fields"] = enc_fields({k: dec.get(k, "") for k in NOTE_FIELDS})
                note.setdefault("doctor_user_id", names.get(note.get("doctor_name")))
            notes.append(note)
        upd["clinical_notes"] = notes
        await db.patient_records.update_one({"_id": doc["_id"]}, {"$set": upd, "$unset": {"encrypted_data": ""}})
        n += 1
    return n
