"""Documents médicaux (compte rendu, résumé patient, lettre, certificat, suivi) : brouillon IA ou manuel → validation signée."""
import hashlib
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, require_roles
from ai_control import ai_guard, record_use
from cabinet import assert_active_doctor, assert_onmg
from care import assert_care, log_access, NEED_FULL
from routers.records import visible_record
from notify import notify_user
from security import encrypt_json, decrypt_json
import report_ai

router = APIRouter(prefix="/api/reports", tags=["reports"])
KIND_RE = "^(compte_rendu|resume_patient|lettre_orientation|certificat|rapport_suivi)$"
CLINIC_ONLY = "Compte rendu de clinique : signature et remise depuis l'espace Clinique."
NOT_VALIDATED = "Document non validé : rien n'est envoyé, imprimé ni versé au dossier sans « Je valide ce document »."


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _doctor(user: dict) -> dict:
    return await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1, "specialty": 1, "name": 1,
                                                                     "report_templates": 1, "signature_png": 1}) or {}


def _out(doc: dict, with_content: bool = True) -> dict:
    out = {k: doc.get(k) for k in ("id", "patient_id", "kind", "status", "ai_generated", "version", "doctor_name", "created_at",
                                   "updated_at", "validated_at", "sent_at", "signature_hash", "recipient", "consult_ref", "rx_auto")}
    out["label"] = report_ai.LABELS[doc["kind"]]
    out["versions"] = [{"version": v["version"], "validated_at": v["validated_at"], "signature_hash": v["signature_hash"]}
                       for v in doc.get("versions", [])]
    if with_content:
        out["sections"] = decrypt_json(doc["enc"]) or []
    return out


@router.get("/templates")
async def templates(user: dict = Depends(require_roles("doctor"))):
    d = await _doctor(user)
    custom = d.get("report_templates") or {}
    return {"items": [{"kind": k, "label": label, "sections": report_ai.sections_for(k, d.get("specialty"), custom.get(k)),
                       "instructions": (custom.get(k) or {}).get("instructions", ""), "custom": bool(custom.get(k)),
                       "catalog": _catalog(k, d.get("specialty"))}
                      for k, label in report_ai.LABELS.items()]}


def _catalog(kind: str, specialty: str | None) -> list[str]:
    base = report_ai.sections_for(kind, specialty, None)
    return base + [t for t in report_ai.SECTIONS["compte_rendu"] if t not in base]


class TemplateIn(BaseModel):
    sections: list[str] = Field(min_length=1, max_length=15)
    instructions: str = Field(default="", max_length=600)


@router.put("/templates/{kind}")
async def save_template(kind: str, body: TemplateIn, user: dict = Depends(require_roles("doctor"))):
    if kind not in report_ai.LABELS:
        raise HTTPException(404, "Modèle inconnu")
    d = await _doctor(user)
    allowed = _catalog(kind, d.get("specialty"))
    # Titres choisis uniquement dans la liste du modèle : jamais de texte libre saisi comme titre.
    sections = [t for t in allowed if t in {s.strip() for s in body.sections}]
    if not sections:
        raise HTTPException(400, "Choisissez au moins une section du modèle")
    await db.doctors.update_one({"user_id": str(user["_id"])}, {"$set": {f"report_templates.{kind}": {"sections": sections, "instructions": body.instructions.strip()}}})
    return await templates(user)


@router.delete("/templates/{kind}")
async def reset_template(kind: str, user: dict = Depends(require_roles("doctor"))):
    await db.doctors.update_one({"user_id": str(user["_id"])}, {"$unset": {f"report_templates.{kind}": ""}})
    return await templates(user)


class DraftIn(BaseModel):
    patient_id: str
    kind: str = Field(pattern=KIND_RE)
    use_ai: bool = True
    motif: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=8000)
    exam: str = Field(default="", max_length=8000)
    diagnosis: str = Field(default="", max_length=1000)
    icd10: str = Field(default="", max_length=200)
    rx_client_refs: list[str] = []
    recipient: str = Field(default="", max_length=200)
    next_appointment: str = Field(default="", max_length=200)
    treatment: str = Field(default="", max_length=4000)
    vitals: str = Field(default="", max_length=1000)
    consult_ref: str | None = Field(default=None, max_length=64)


def _prefill(title: str, body: "DraftIn", rx: list[str], used: set) -> str:
    """Rédaction sans IA : reprise des saisies de la consultation (le médecin relit et modifie)."""
    t = title.lower()
    pick = [(("motif",), body.motif), (("anamn", "histoire"), body.note), (("examen", "clinique", "observation"), "\n".join(filter(None, [body.vitals.strip(), body.exam.strip()]))),
            (("diagnost", "conclusion"), body.diagnosis + (f" (CIM-10 {body.icd10})" if body.icd10 and body.diagnosis else "")),
            (("traitement", "prescri", "ordonnance"), "; ".join(rx) or body.treatment),
            (("suivi", "rendez-vous", "contrôle", "surveillance"), body.next_appointment)]
    for i, (keys, value) in enumerate(pick):
        if any(k in t for k in keys) and value.strip() and i not in used:
            used.add(i)
            return value.strip()
    return report_ai.TODO


def _age(birth: str | None) -> str:
    if not birth:
        return "non renseigné"
    b = datetime.strptime(birth, "%Y-%m-%d").date()
    t = datetime.now(timezone.utc).date()
    return f"{t.year - b.year - ((t.month, t.day) < (b.month, b.day))} ans"


def _n(v) -> str:
    return (f"{float(v):g}").replace(".", ",") if isinstance(v, (int, float)) else str(v)


def _rx_line(i: dict) -> str:
    slots = [f"{_n(i['intakes'][k])} {lbl}" for k, lbl in (("morning", "matin"), ("noon", "midi"), ("evening", "soir"), ("bedtime", "coucher"))
             if (i.get("intakes") or {}).get(k)]
    days = f"pendant {i['duration_days']} jours" if i.get("duration_days") else (i.get("duration") or "")
    strength = i.get("strength") if i.get("strength") and (i.get("strength") or "").replace(" ", "").lower() not in (i.get("name") or "").replace(" ", "").lower() else ""
    return " ".join(filter(None, [i.get("name"), strength, ", ".join(slots) or i.get("dosage"), days]))


async def _context(body: DraftIn, user: dict, acc: dict) -> str:
    """Données minimales : jamais le nom ni le téléphone du patient ; accès limité = allergies seulement."""
    patient = await db.users.find_one({"_id": ObjectId(body.patient_id)}, {"name": 1, "phone": 1, "birth_date": 1}) or {}
    data = visible_record(await db.patient_records.find_one({"patient_id": body.patient_id}), acc, str(user["_id"]))
    rx = []
    async for p in db.prescriptions.find({"doctor_id": str(user["_id"]), "client_ref": {"$in": body.rx_client_refs or ["-"]},
                                          "status": {"$ne": "CANCELLED"}}, {"encrypted_items": 1}):
        rx += [_rx_line(i) for i in decrypt_json(p["encrypted_items"]) or []]
    vitals = ", ".join(f"{k} {v}" for k, v in (data.get("vitals") or {}).items() if v)
    s = lambda t: report_ai.scrub(t, patient.get("name"), patient.get("phone"))  # noqa: E731
    lines = [f"Âge : {_age(patient.get('birth_date'))}",
             f"Allergies : {', '.join(data.get('allergies') or []) or 'aucune renseignée'}",
             f"Antécédents : {s(data.get('antecedents') or '') or 'non renseignés'}",
             f"Traitements en cours : {s(data.get('treatments') or '') or 'non renseignés'}",
             f"Grossesse : {'oui' if data.get('pregnant') else 'non renseignée'} ; allaitement : {'oui' if data.get('breastfeeding') else 'non renseigné'}",
             f"Constantes : {vitals or 'non renseignées'}",
             f"Motif : {s(body.motif) or 'non renseigné'}",
             f"Notes du médecin : {s(body.note) or 'aucune'}",
             f"Diagnostic retenu par le médecin : {s(body.diagnosis) or 'non renseigné'}" + (f" (CIM-10 {body.icd10})" if body.icd10 else ""),
             f"Ordonnance de la consultation : {'; '.join(rx) or s(body.treatment) or 'aucune'}",
             f"Prochain rendez-vous planifié : {body.next_appointment or 'non planifié'}"]
    if body.recipient:
        lines.append(f"Destinataire : {s(body.recipient)}")
    return "\n".join(lines)


@router.post("/draft")
async def create_draft(body: DraftIn, user: dict = Depends(require_roles("doctor"))):
    await assert_active_doctor(user)
    acc = await assert_care(user, body.patient_id, log=False)
    if body.consult_ref:
        # Un seul compte rendu par consultation : un second appel renvoie le document existant.
        prev = await db.medical_reports.find_one({"consult_ref": body.consult_ref, "doctor_user_id": str(user["_id"])}, {"_id": 0})
        if prev:
            return _out(prev)
    d = await _doctor(user)
    tpl = (d.get("report_templates") or {}).get(body.kind) or {}
    titles = report_ai.sections_for(body.kind, d.get("specialty"), tpl)
    rx: list[str] = []
    if body.use_ai:
        state = await ai_guard(user)
        try:
            sections = await report_ai.draft(body.kind, titles, await _context(body, user, acc), tpl.get("instructions", ""))
            sections = [{"title": t, "content": (sections[i].get("content") if i < len(sections) else "") or ""} for i, t in enumerate(titles)]
        except Exception:
            raise HTTPException(502, "Assistant de rédaction indisponible. Réessayez ou rédigez vous-même.")
        await record_use(user, body.kind, state)
    else:
        rx = []
        async for p in db.prescriptions.find({"doctor_id": str(user["_id"]), "client_ref": {"$in": body.rx_client_refs or ["-"]},
                                              "status": {"$ne": "CANCELLED"}}, {"encrypted_items": 1}):
            rx += [_rx_line(i) for i in decrypt_json(p["encrypted_items"]) or []]
        used: set = set()
        sections = [{"title": t, "content": _prefill(t, body, rx, used)} for t in titles]
    doc = {"id": str(uuid.uuid4()), "patient_id": body.patient_id, "doctor_user_id": str(user["_id"]), "doctor_name": user.get("name"),
           "kind": body.kind, "status": "DRAFT", "ai_generated": body.use_ai, "version": 1, "recipient": body.recipient or None,
           "enc": encrypt_json(sections), "versions": [], "consult_ref": body.consult_ref, "rx_client_refs": body.rx_client_refs, "rx_auto": bool(not body.use_ai and (rx or body.treatment)), "created_at": _now(), "updated_at": _now()}
    await db.medical_reports.create_index([("doctor_user_id", 1), ("consult_ref", 1)], unique=True,
                                          partialFilterExpression={"consult_ref": {"$type": "string"}})
    try:
        await db.medical_reports.insert_one(dict(doc))
    except DuplicateKeyError:
        return _out(await db.medical_reports.find_one({"consult_ref": body.consult_ref, "doctor_user_id": str(user["_id"])}, {"_id": 0}))
    return _out(doc)


async def _own(report_id: str, user: dict) -> dict:
    doc = await db.medical_reports.find_one({"id": report_id, "doctor_user_id": str(user["_id"])}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Document introuvable")
    return doc


class SectionIn(BaseModel):
    title: str = Field(max_length=80)
    content: str = Field(max_length=8000)


class UpdateIn(BaseModel):
    sections: list[SectionIn] = Field(min_length=1, max_length=20)


@router.put("/{report_id}")
async def update(report_id: str, body: UpdateIn, user: dict = Depends(require_roles("doctor"))):
    doc = await _own(report_id, user)
    # Titres de section figés par le modèle : jamais remplacés par le texte saisi.
    titles = [s.get("title") for s in (decrypt_json(doc.get("enc")) or [])]
    secs = [{"title": titles[i] if i < len(titles) and titles[i] else s.title, "content": s.content} for i, s in enumerate(body.sections)]
    upd = {"enc": encrypt_json(secs), "updated_at": _now(), "status": "DRAFT"}
    if doc["status"] != "DRAFT":
        upd["version"] = doc["version"] + 1
    await db.medical_reports.update_one({"id": report_id}, {"$set": upd})
    return _out(await _own(report_id, user))


@router.post("/{report_id}/validate")
async def validate(report_id: str, user: dict = Depends(require_roles("doctor"))):
    doc = await _own(report_id, user)
    if doc.get("clinic_visit_id"):
        raise HTTPException(409, CLINIC_ONLY)
    if doc["status"] != "DRAFT":
        raise HTTPException(409, "Document déjà validé")
    await assert_onmg(user)
    now = _now()
    sig = hashlib.sha256(f"{doc['enc']}|{user['_id']}|{now}|v{doc['version']}".encode()).hexdigest()
    version = {"version": doc["version"], "enc": doc["enc"], "validated_at": now, "signature_hash": sig, "signed_by": user.get("name")}
    await db.medical_reports.update_one({"id": report_id}, {"$set": {"status": "VALIDATED", "validated_at": now, "signature_hash": sig},
                                                            "$push": {"versions": version}})
    return _out(await _own(report_id, user))


@router.post("/{report_id}/send")
async def send(report_id: str, user: dict = Depends(require_roles("doctor"))):
    doc = await _own(report_id, user)
    if doc.get("clinic_visit_id"):
        raise HTTPException(409, CLINIC_ONLY)
    if doc["status"] not in ("VALIDATED", "SENT"):
        raise HTTPException(409, NOT_VALIDATED)
    patient = await db.users.find_one({"_id": ObjectId(doc["patient_id"])})
    res = await notify_user(patient, f"DocSoins : {user.get('name')} a déposé un document ({report_ai.LABELS[doc['kind']]}) "
                                     "dans votre espace DocSoins (Mon DMP).", subject="Nouveau document médical")
    await db.medical_reports.update_one({"id": report_id}, {"$set": {"status": "SENT", "sent_at": _now()}})
    return {"status": res.get("phone") or "sent"}


@router.get("/patient/{patient_id}")
async def by_patient(patient_id: str, user: dict = Depends(get_current_user)):
    acc = await assert_care(user, patient_id, log=False)
    q = {"patient_id": patient_id}
    if user["role"] == "patient":
        q["versions.0"] = {"$exists": True}
        q["hidden_from_patient"] = {"$ne": True}
    elif acc["level"] == "full":
        q["$or"] = [{"doctor_user_id": str(user["_id"])}, {"versions.0": {"$exists": True}}]
        await log_access(user, patient_id, acc, "Comptes rendus")
    else:
        q["doctor_user_id"] = str(user["_id"])
    docs = await db.medical_reports.find(q, {"_id": 0}).sort("created_at", -1).to_list(100)
    out = []
    for d in docs:
        o = _out(d, with_content=False)
        mine = d["doctor_user_id"] == str(user["_id"])
        last = d["versions"][-1] if d.get("versions") else None
        o["sections"] = decrypt_json(d["enc"]) if mine else (decrypt_json(last["enc"]) if last else [])
        o["mine"] = mine
        if not mine and last:
            o.update(version=last["version"], validated_at=last["validated_at"], signature_hash=last["signature_hash"])
        out.append(o)
    return {"items": out}


@router.get("/{report_id}/document")
async def document(report_id: str, user: dict = Depends(get_current_user)):
    doc = await db.medical_reports.find_one({"id": report_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Document introuvable")
    acc = await assert_care(user, doc["patient_id"], log=False)
    if user["role"] == "doctor" and doc["doctor_user_id"] != str(user["_id"]):
        if acc["level"] != "full":
            raise HTTPException(403, NEED_FULL)
        await log_access(user, doc["patient_id"], acc, "Compte rendu (PDF)")
    if not doc.get("versions"):
        raise HTTPException(409, NOT_VALIDATED)
    last = doc["versions"][-1]
    from routers.prescriptions import _issuer_snapshot, _decrypt
    doctor, clinic = await _issuer_snapshot(doc["doctor_user_id"])
    doctor = doctor or {}
    patient = await db.users.find_one({"_id": ObjectId(doc["patient_id"])}, {"name": 1, "birth_date": 1}) or {}
    day = (doc.get("created_at") or "")[:10]
    cons = await db.consultations.find_one({"client_ref": doc.get("consult_ref"), "doctor_user_id": doc["doctor_user_id"]}, {"rx_client_refs": 1}) if doc.get("consult_ref") else None
    refs = list(dict.fromkeys([*(doc.get("rx_client_refs") or []), *((cons or {}).get("rx_client_refs") or [])]))
    if refs or doc.get("consult_ref"):
        items = []
        async for p in db.prescriptions.find({"doctor_id": doc["doctor_user_id"], "client_ref": {"$in": refs or ["-"]}, "status": {"$ne": "CANCELLED"},
                                              "superseded_by": None}, {"_id": 0}).sort("created_at", 1):
            items += _decrypt(p).get("items") or []
    else:
        rx = await db.prescriptions.find_one({"doctor_id": doc["doctor_user_id"], "patient_id": doc["patient_id"], "created_at": {"$regex": f"^{day}"},
                                              "status": {"$ne": "CANCELLED"}}, {"_id": 0}, sort=[("created_at", -1)])
        items = (_decrypt(rx).get("items") or []) if rx else []
    return {**_out(doc, with_content=False), "sections": decrypt_json(last["enc"]), "validated_version": last["version"],
            "validated_at": last["validated_at"], "signature_hash": last["signature_hash"],
            "verify_code": last["signature_hash"][:8].upper(), "clinic": clinic, "rx_items": items,
            "doctor": {**{k: v for k, v in doctor.items() if k != "signature"}, "signature_png": doctor.get("signature")},
            "patient": {"name": patient.get("name"), "birth_date": patient.get("birth_date")}}


@router.get("/verify/{code}")
async def verify(code: str):
    """Vérification publique d'un document signé via son code court (8 caractères)."""
    c = code.strip().lower()
    if len(c) != 8 or not all(ch in "0123456789abcdef" for ch in c):
        raise HTTPException(400, "Code invalide")
    doc = await db.medical_reports.find_one({"versions.signature_hash": {"$regex": f"^{c}"}}, {"_id": 0, "kind": 1, "doctor_name": 1, "versions": 1})
    if not doc:
        raise HTTPException(404, "Aucun document ne correspond à ce code")
    v = next(x for x in doc["versions"] if x["signature_hash"].startswith(c))
    last = doc["versions"][-1]
    replaced = last["signature_hash"] != v["signature_hash"]
    return {"valid": not replaced, "state": "REPLACED" if replaced else "VALID", "replaced_by_code": last["signature_hash"][:8].upper() if replaced else None,
            "label": report_ai.LABELS[doc["kind"]], "doctor_name": doc.get("doctor_name"), "validated_at": v["validated_at"]}
