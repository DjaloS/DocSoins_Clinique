"""Ordonnances sécurisées : contenu chiffré, versions, statuts, code unique vérifiable par QR."""
import os
import hmac
import uuid
import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from database import db
from auth import get_current_user, require_roles
from security import encrypt_json, decrypt_json
from routers.clinics import clinic_address
from cabinet import assert_active_doctor, assert_onmg
from care import assert_care, log_access
from mailer import deliver

router = APIRouter(prefix="/api/prescriptions", tags=["prescriptions"])
v1_router = APIRouter(prefix="/api/v1/prescriptions", tags=["prescriptions-v1"])

STATUSES = ("ISSUED", "DISPENSED", "PARTIAL", "CANCELLED")
SHARE_HOURS = 72


class Intakes(BaseModel):
    morning: float = Field(default=0, ge=0, le=20)
    noon: float = Field(default=0, ge=0, le=20)
    evening: float = Field(default=0, ge=0, le=20)
    bedtime: float = Field(default=0, ge=0, le=20)


class DrugItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    drug_id: str | None = None
    off_catalog: bool = False
    dci: str = ""
    form: str = ""
    strength: str = ""
    route: str = ""
    unit: str = ""
    intakes: Intakes = Intakes()
    meal: str = ""
    duration_days: int | None = Field(default=None, ge=0, le=3650)
    quantity: float | None = Field(default=None, ge=0)
    presentation: str = Field("", max_length=200)
    box_size: int | None = Field(default=None, ge=1, le=10000)
    boxes: int | None = Field(default=None, ge=0, le=1000)
    non_substitutable: bool = False
    dosage: str = ""
    duration: str = ""
    instructions: str = ""


class PrescriptionIn(BaseModel):
    patient_id: str
    patient_name: str
    appointment_id: str | None = None
    items: list[DrugItem] = Field(min_length=1, max_length=30)
    notes: str = ""
    client_ref: str | None = Field(default=None, max_length=64)
    validity_days: int = Field(default=90, ge=1, le=365)
    renewals: int = Field(default=0, ge=0, le=12)
    patient_weight: str | None = Field(default=None, max_length=10)
    alerts_ack: list[str] = Field(default_factory=list, max_length=60)
    replaces_id: str | None = None
    renew_of: str | None = None


def _public_code() -> str:
    return "ORD-" + uuid.uuid4().hex[:10].upper()


def _status(doc: dict) -> str:
    s = doc.get("status")
    return "ISSUED" if s in (None, "ACTIVE") else s


async def _issuer_snapshot(doctor_user_id: str | None) -> tuple[dict | None, dict | None]:
    """Fige l'identité du praticien et de la structure au moment de la prescription."""
    d = await db.doctors.find_one({"user_id": doctor_user_id}, {"_id": 0}) if doctor_user_id else None
    if not d:
        return None, None
    doctor = {"name": d.get("name"), "specialty": d.get("specialty"), "onmg_number": d.get("onmg_number") or "",
              "signature": d.get("signature_png"), "address": d.get("address") or "", "phone": d.get("phone") or "",
              "district": d.get("district") or ""}
    c = await db.clinics.find_one({"id": d.get("clinic_id")}, {"_id": 0}) if d.get("clinic_id") else None
    clinic = None
    if c:
        clinic = {"name": c.get("name"), "address": clinic_address(c), "phone": c.get("phone") or "",
                  "email": c.get("email") or "", "approval_number": c.get("approval_number") or ""}
    from routers.clinic_mode import clinic_header_for
    clinic = await clinic_header_for(doctor_user_id) or clinic
    return doctor, clinic


@v1_router.get("/offline-key")
async def offline_key(user: dict = Depends(require_roles("doctor", "patient", "secretary", "admin"))):
    """Clé AES-256 propre à l'utilisateur pour chiffrer ses données hors ligne dans le navigateur."""
    raw = hmac.new(os.environ["JWT_SECRET"].encode(), f"offline-rx:{user['_id']}".encode(), hashlib.sha256).digest()
    return {"key": base64.b64encode(raw).decode()}


@v1_router.post("")
async def create_prescription_v1(body: PrescriptionIn, user: dict = Depends(require_roles("doctor"))):
    return await create_prescription(body, user)


@router.post("")
async def create_prescription(body: PrescriptionIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    await assert_onmg(user)
    if not (await db.doctors.find_one({"user_id": str(user["_id"])}, {"signature_png": 1}) or {}).get("signature_png"):
        raise HTTPException(409, "Ajoutez votre signature dans Mon cabinet pour signer vos ordonnances.")
    await assert_care(user, body.patient_id, log=False)
    uid = str(user["_id"])
    if body.client_ref:
        existing = await db.prescriptions.find_one({"doctor_id": uid, "client_ref": body.client_ref})
        if existing:
            return _decrypt(existing)
    try:
        patient = await db.users.find_one({"_id": ObjectId(body.patient_id)})
    except (InvalidId, TypeError):
        patient = None
    if not patient:
        raise HTTPException(400, "Patient introuvable")
    old = None
    if body.replaces_id:
        old = await db.prescriptions.find_one({"id": body.replaces_id, "doctor_id": uid})
        if not old:
            raise HTTPException(404, "Ordonnance à corriger introuvable")
        if old.get("patient_id") != body.patient_id:
            raise HTTPException(400, "La correction doit concerner le même patient")
        if _status(old) != "ISSUED":
            raise HTTPException(409, "Seule une ordonnance émise et non délivrée peut être corrigée")
    now = datetime.now(timezone.utc)
    code = _public_code()
    items = [i.model_dump() for i in body.items]
    content_hash = hashlib.sha256((code + str(items)).encode()).hexdigest()
    doctor_snap, clinic_snap = await _issuer_snapshot(uid)
    doc = {
        "id": str(uuid.uuid4()),
        "code": code,
        "content_hash": content_hash,
        "doctor_id": uid,
        "doctor_name": user["name"],
        "patient_id": body.patient_id,
        "patient_name": body.patient_name,
        "patient_birth_date": patient.get("birth_date"),
        "doctor_snapshot": doctor_snap,
        "clinic_snapshot": clinic_snap,
        "appointment_id": body.appointment_id,
        "client_ref": body.client_ref,
        "encrypted_items": encrypt_json(items),
        "encrypted_notes": encrypt_json(body.notes),
        "encrypted_extra": encrypt_json({"patient_weight": body.patient_weight, "alerts_ack": body.alerts_ack}),
        "status": "ISSUED",
        "version": (old.get("version") or 1) + 1 if old else 1,
        "root_id": (old.get("root_id") or old["id"]) if old else None,
        "replaces_id": old["id"] if old else None,
        "renewals": body.renewals,
        "valid_until": (now + timedelta(days=body.validity_days)).isoformat(),
        "created_at": now.isoformat(),
    }
    if old:
        res = await db.prescriptions.update_one(
            {"id": old["id"], "status": {"$in": ["ISSUED", "ACTIVE", None]}},
            {"$set": {"status": "CANCELLED", "superseded_by": doc["id"], "cancelled_at": now.isoformat()}})
        if not res.modified_count:
            raise HTTPException(409, "Cette ordonnance vient d'être corrigée ou délivrée")
    try:
        await db.prescriptions.insert_one(dict(doc))
    except Exception:
        if old:
            await db.prescriptions.update_one({"id": old["id"]}, {"$set": {"status": "ISSUED"},
                                                                    "$unset": {"superseded_by": "", "cancelled_at": ""}})
        raise
    if old:
        await rx_event(old["id"], "CORRECTED", user, f"Remplacée par {doc['code']}")
    if body.renew_of:
        src = await db.prescriptions.find_one({"id": body.renew_of, "doctor_id": uid, "patient_id": body.patient_id}, {"_id": 1})
        if src:
            await rx_event(body.renew_of, "RENEWED", user, f"Renouvelée par {doc['code']}")
    await rx_event(doc["id"], "ISSUED", user)
    return _decrypt(doc)


def _boxes(q: str | None) -> int | None:
    import re
    m = re.match(r"\s*(\d+)", q or "")
    return int(m.group(1)) if m else None


async def create_clinic_prescription(p: dict, v: dict, lines: list[dict], renewals: int, weight: str | None) -> dict:
    """Ordonnance signée DocSoins émise depuis une consultation en clinique (même modèle, même PDF, même code de vérification)."""
    uid = p["user_id"]
    patient = await db.users.find_one({"_id": ObjectId(v["patient_id"])}, {"birth_date": 1}) or {}
    doctor, _ = await _issuer_snapshot(uid)
    member = await db.clinic_members.find_one({"clinic_id": p["clinic_id"], "user_id": uid}, {"specialty": 1, "signature_png": 1}) or {}
    if not doctor:
        doctor = {"name": p["user"].get("name"), "specialty": member.get("specialty") or "Médecin", "onmg_number": "", "signature": member.get("signature_png"),
                  "address": "", "phone": "", "district": p["clinic"].get("city") or ""}
    else:
        doctor["specialty"] = member.get("specialty") or doctor.get("specialty")
        doctor["signature"] = member.get("signature_png") or doctor.get("signature")
    doctor["address"] = ""
    c = p["clinic"]
    clinic = {"name": c["name"], "address": ", ".join(x for x in (c.get("address"), c.get("city"), c.get("country")) if x),
              "phone": c.get("phone") or "", "email": "", "approval_number": ""}
    items = [DrugItem(name=li["name"], off_catalog=bool(li.get("off_list")), form=li.get("form") or "", intakes=Intakes(**(li.get("intakes") or {})),
                      dosage=li.get("posology") or "", duration=li.get("duration") or "", boxes=_boxes(li.get("quantity")),
                      instructions="À préciser par la pharmacie" if li.get("off_list") else "").model_dump() for li in lines]
    now = datetime.now(timezone.utc)
    code = _public_code()
    doc = {"id": str(uuid.uuid4()), "code": code, "content_hash": hashlib.sha256((code + str(items)).encode()).hexdigest(),
           "doctor_id": uid, "doctor_name": p["user"].get("name"), "patient_id": v["patient_id"], "patient_name": v.get("patient_name"),
           "patient_birth_date": patient.get("birth_date"), "doctor_snapshot": doctor, "clinic_snapshot": clinic,
           "clinic_id": p["clinic_id"], "clinic_visit_id": v["id"], "sent": True,
           "encrypted_items": encrypt_json(items), "encrypted_notes": encrypt_json(""),
           "encrypted_extra": encrypt_json({"patient_weight": weight, "alerts_ack": []}), "status": "ISSUED", "version": 1,
           "renewals": renewals, "valid_until": (now + timedelta(days=90)).isoformat(), "created_at": now.isoformat()}
    await db.prescriptions.insert_one(dict(doc))
    await rx_event(doc["id"], "ISSUED", p["user"])
    return {"id": doc["id"], "code": code}


async def clinic_rx_new_version(p: dict, rx_id: str, old_name: str, product: str) -> dict | None:
    """Équivalent accepté par le médecin : nouvelle version de l'ordonnance, l'ancienne est conservée (remplacée)."""
    old = await db.prescriptions.find_one({"id": rx_id, "clinic_id": p["clinic_id"]}, {"_id": 0})
    if not old:
        return None
    items = decrypt_json(old["encrypted_items"]) or []
    it = next((i for i in items if i.get("name") == old_name), None)
    if not it:
        return None
    it.update(name=product, off_catalog=False, instructions=f"Équivalent de {old_name}, accepté par le médecin")
    now = datetime.now(timezone.utc)
    code = _public_code()
    keep = ("doctor_id", "doctor_name", "patient_id", "patient_name", "patient_birth_date", "doctor_snapshot", "clinic_snapshot", "clinic_id",
            "clinic_visit_id", "sent", "encrypted_notes", "encrypted_extra", "renewals", "valid_until")
    doc = {**{k: old.get(k) for k in keep}, "id": str(uuid.uuid4()), "code": code, "content_hash": hashlib.sha256((code + str(items)).encode()).hexdigest(),
           "encrypted_items": encrypt_json(items), "status": "ISSUED", "version": (old.get("version") or 1) + 1,
           "root_id": old.get("root_id") or old["id"], "replaces_id": old["id"], "created_at": now.isoformat()}
    await db.prescriptions.insert_one(dict(doc))
    await db.prescriptions.update_one({"id": old["id"]}, {"$set": {"status": "CANCELLED", "superseded_by": doc["id"], "cancelled_at": now.isoformat()}})
    await rx_event(old["id"], "CORRECTED", p["user"], f"Remplacée par {code} (équivalent accepté)")
    await rx_event(doc["id"], "ISSUED", p["user"])
    return {"id": doc["id"], "code": code, "version": doc["version"]}


def _decrypt(doc: dict) -> dict:
    extra = decrypt_json(doc.get("encrypted_extra")) or {}
    return {
        "id": doc["id"],
        "code": doc["code"],
        "content_hash": doc["content_hash"],
        "doctor_name": doc.get("doctor_name"),
        "patient_id": doc.get("patient_id"),
        "patient_name": doc.get("patient_name"),
        "client_ref": doc.get("client_ref"),
        "items": decrypt_json(doc.get("encrypted_items")) or [],
        "notes": decrypt_json(doc.get("encrypted_notes")) or "",
        "patient_weight": extra.get("patient_weight"),
        "alerts_ack": extra.get("alerts_ack") or [],
        "status": _status(doc),
        "version": doc.get("version") or 1,
        "replaces_id": doc.get("replaces_id"),
        "superseded_by": doc.get("superseded_by"),
        "cancel_reason": doc.get("cancel_reason"),
        "cancelled_at": doc.get("cancelled_at"),
        "renewals": doc.get("renewals") or 0,
        "valid_until": doc.get("valid_until"),
        "dispensed_at": doc.get("dispensed_at"),
        "created_at": doc.get("created_at"),
    }


@router.get("/mine")
async def mine(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100), user: dict = Depends(get_current_user)):
    query = {"patient_id": str(user["_id"])}
    docs = await db.prescriptions.find(query).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.prescriptions.count_documents(query)
    return {"items": [_decrypt(d) for d in docs], "total": total, "has_more": skip + len(docs) < total}


@router.get("/patient/{patient_id}")
async def by_patient(patient_id: str, user: dict = Depends(require_roles("doctor"))):
    acc = await assert_care(user, patient_id, log=False)
    uid = str(user["_id"])
    q = {"patient_id": patient_id}
    if acc["level"] == "full":
        await log_access(user, patient_id, acc, "Ordonnances")
    else:
        q["doctor_id"] = uid
    docs = await db.prescriptions.find(q).sort("created_at", -1).to_list(100)
    return {"items": [{**_decrypt(d), "mine": d.get("doctor_id") == uid} for d in docs]}


@router.get("/verify/{code}")
async def verify(code: str):
    """Vérification publique via QR code (contenu non sensible)."""
    c = code.strip().upper()
    doc = await db.prescriptions.find_one({"code": c}) or (await db.prescriptions.find_one({"code": {"$regex": f"^ORD-{c}"}}) if len(c) == 8 and c.isalnum() else None)
    if not doc:
        raise HTTPException(404, "Ordonnance introuvable ou non valide")
    status = _status(doc)
    expired = bool(doc.get("valid_until")) and doc["valid_until"] < datetime.now(timezone.utc).isoformat()
    state = "REPLACED" if doc.get("superseded_by") else "CANCELLED" if status == "CANCELLED" else "EXPIRED" if expired else "VALID" if status in ("ISSUED", "PARTIAL") else status
    newer = await db.prescriptions.find_one({"id": doc["superseded_by"]}, {"_id": 0, "code": 1}) if doc.get("superseded_by") else None
    birth = doc.get("patient_birth_date")
    if not birth and ObjectId.is_valid(doc.get("patient_id") or ""):
        p = await db.users.find_one({"_id": ObjectId(doc["patient_id"])}, {"birth_date": 1})
        birth = (p or {}).get("birth_date")
    initials = " ".join(f"{w[0].upper()}." for w in (doc.get("patient_name") or "").split() if w[:1].isalpha())
    return {
        "valid": state == "VALID",
        "state": state,
        "replaced_by_code": (newer or {}).get("code"),
        "code": doc["code"],
        "doctor_name": doc.get("doctor_name"),
        "patient_initials": initials,
        "patient_birth_year": str(birth)[:4] if birth else None,
        "status": status,
        "expired": expired,
        "valid_until": doc.get("valid_until"),
        "version": doc.get("version") or 1,
        "created_at": doc.get("created_at"),
        "content_hash": doc["content_hash"],
    }


async def _owned(prescription_id: str, user: dict) -> dict:
    doc = await db.prescriptions.find_one({"id": prescription_id})
    if not doc or doc.get("doctor_id") != str(user["_id"]):
        raise HTTPException(404, "Ordonnance introuvable")
    return doc


class CancelIn(BaseModel):
    reason: str = Field(max_length=300)

    @field_validator("reason")
    @classmethod
    def _min(cls, v: str) -> str:
        if len(v.strip()) < 5:
            raise ValueError("Motif obligatoire (5 caractères minimum)")
        return v.strip()


async def rx_event(rx_id: str, kind: str, user: dict, detail: str | None = None) -> None:
    await db.prescription_events.insert_one({"prescription_id": rx_id, "type": kind, "by": str(user["_id"]), "by_name": user.get("name"),
                                             "detail": detail, "at": datetime.now(timezone.utc).isoformat()})


@router.post("/{prescription_id}/cancel")
async def cancel(prescription_id: str, body: CancelIn, user: dict = Depends(require_roles("doctor"))):
    doc = await _owned(prescription_id, user)
    if _status(doc) != "ISSUED":
        raise HTTPException(409, "Seule une ordonnance émise et non délivrée peut être annulée")
    await db.prescriptions.update_one({"id": doc["id"]}, {"$set": {"status": "CANCELLED", "cancel_reason": body.reason.strip(),
                                                                    "cancelled_at": datetime.now(timezone.utc).isoformat()}})
    await rx_event(doc["id"], "CANCELLED", user, body.reason.strip())
    return {"status": "CANCELLED"}


@router.get("/{prescription_id}/events")
async def events(prescription_id: str, user: dict = Depends(require_roles("doctor"))):
    await _owned(prescription_id, user)
    return {"items": await db.prescription_events.find({"prescription_id": prescription_id}, {"_id": 0}).sort("at", 1).to_list(100)}


class DispenseIn(BaseModel):
    status: str = Field(pattern="^(DISPENSED|PARTIAL)$")


@router.post("/{prescription_id}/dispense")
async def dispense(prescription_id: str, body: DispenseIn, user: dict = Depends(require_roles("admin"))):
    """Délivrance enregistrée (en attendant le module pharmacie qui scannera le QR)."""
    doc = await db.prescriptions.find_one({"id": prescription_id})
    if not doc:
        raise HTTPException(404, "Ordonnance introuvable")
    if _status(doc) not in ("ISSUED", "PARTIAL"):
        raise HTTPException(409, "Ordonnance non délivrable")
    await db.prescriptions.update_one({"id": doc["id"]}, {"$set": {"status": body.status,
                                                                    "dispensed_at": datetime.now(timezone.utc).isoformat()}})
    return {"status": body.status}


class ShareIn(BaseModel):
    channel: str = Field(pattern="^(EMAIL|SMS|WHATSAPP)$")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/{prescription_id}/share")
async def share(prescription_id: str, body: ShareIn, user: dict = Depends(require_roles("doctor"))):
    doc = await _owned(prescription_id, user)
    if _status(doc) == "CANCELLED":
        raise HTTPException(409, "Ordonnance annulée")
    try:
        patient = await db.users.find_one({"_id": ObjectId(doc["patient_id"])})
    except (InvalidId, TypeError):
        patient = None
    if not patient or not patient.get("email") or patient["email"].endswith(".local"):
        raise HTTPException(400, "Le patient n'a pas d'adresse e-mail enregistrée")
    token = secrets.token_urlsafe(24)
    expires = datetime.now(timezone.utc) + timedelta(hours=SHARE_HOURS)
    await db.rx_share_links.insert_one({"token_hash": _token_hash(token), "prescription_id": doc["id"],
                                        "expires_at": expires.isoformat(), "channel": body.channel,
                                        "created_by": str(user["_id"]), "created_at": datetime.now(timezone.utc).isoformat()})
    link = f"{os.environ['FRONTEND_URL'].rstrip('/')}/o/{token}"
    status = await deliver(patient, "rx", "Votre ordonnance est disponible",
                           [f"Ordonnance de {doc.get('doctor_name')}.", f"Lien sécurisé valable {SHARE_HOURS} h."], link=link, link_label="Voir mon ordonnance")
    return {"status": status, "channel": body.channel, "expires_at": expires.isoformat()}


async def _document_payload(doc: dict) -> dict:
    doctor, clinic = doc.get("doctor_snapshot"), doc.get("clinic_snapshot")
    if not doctor:
        doctor, clinic = await _issuer_snapshot(doc.get("doctor_id"))
        if doctor:
            doctor["signature"] = None
    birth = doc.get("patient_birth_date")
    if not birth:
        try:
            p = await db.users.find_one({"_id": ObjectId(doc["patient_id"])}, {"birth_date": 1})
        except (InvalidId, TypeError, KeyError):
            p = None
        birth = p.get("birth_date") if p else None
    out = _decrypt(doc)
    out.pop("alerts_ack", None)
    out.update({"patient_birth_date": birth, "clinic": clinic,
                "doctor": doctor or {"name": doc.get("doctor_name"), "specialty": "", "onmg_number": ""}})
    return out


@router.get("/shared/{token}")
async def shared(token: str):
    """Lien sécurisé envoyé au patient (SMS / WhatsApp), valable 72 h."""
    link = await db.rx_share_links.find_one({"token_hash": _token_hash(token)})
    if not link or link["expires_at"] < datetime.now(timezone.utc).isoformat():
        raise HTTPException(404, "Lien expiré ou invalide. Demandez un nouvel envoi à votre médecin.")
    doc = await db.prescriptions.find_one({"id": link["prescription_id"]})
    if not doc:
        raise HTTPException(404, "Ordonnance introuvable")
    out = await _document_payload(doc)
    out.pop("patient_id", None)
    return out


@router.get("/{prescription_id}/document")
async def document(prescription_id: str, user: dict = Depends(get_current_user)):
    """Données complètes pour générer l'ordonnance PDF (patient ou prescripteur uniquement)."""
    doc = await db.prescriptions.find_one({"id": prescription_id})
    if not doc:
        raise HTTPException(404, "Ordonnance introuvable")
    uid = str(user["_id"])
    if not (doc.get("patient_id") == uid or doc.get("doctor_id") == uid):
        acc = await assert_care(user, doc["patient_id"], log=False, full=True)
        await log_access(user, doc["patient_id"], acc, "Ordonnance (PDF)")
    return await _document_payload(doc)
