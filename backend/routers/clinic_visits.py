"""DocSoins Clinique (A1b) : visites du jour, numéro de suivi AAMMJJ-NNN, accueil du secrétariat. Droits : clinic_permissions."""
import asyncio
import re
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from clinic_permissions import (CLOSED_STATUSES, ROLE_LABELS, VISIT_LABELS, VISIT_STATUSES, active_roles, can, title_name, transition_denial)
from database import db
from routers.clinic_mode import audit, clinic_access

router = APIRouter(prefix="/api/clinic", tags=["clinic-visits"])

MEDICAL_VIEW = {"medecin", "infirmier"}
ACCUEIL_VIEW = {"secretaire", "administratrice"}
KINDS = {"rdv": "Rendez-vous", "sans_rdv": "Sans rendez-vous", "labo_externe": "Labo seul (ordonnance externe)"}
ACTIVE_MSG = "Ce patient a déjà une visite en cours aujourd'hui dans cette clinique."


async def ensure_visit_indexes() -> None:
    await db.clinic_visits.create_index("id", unique=True)
    await db.clinic_visits.create_index([("clinic_id", 1), ("date", 1)])
    await db.clinic_visits.create_index([("clinic_id", 1), ("tracking_number", 1)], unique=True,
                                        partialFilterExpression={"tracking_number": {"$type": "string"}})
    await db.clinic_visits.create_index([("clinic_id", 1), ("patient_id", 1), ("date", 1)], unique=True,
                                        partialFilterExpression={"active": True})
    await db.clinic_visits.create_index([("clinic_id", 1), ("idem_key", 1)], unique=True,
                                        partialFilterExpression={"idem_key": {"$type": "string"}})
    await db.clinic_visits.create_index([("clinic_id", 1), ("appointment_id", 1)], unique=True,
                                        partialFilterExpression={"appointment_id": {"$type": "string"}})


def _local(p: dict) -> datetime:
    return datetime.now(ZoneInfo(p["clinic"].get("timezone") or "Africa/Conakry"))


def _today(p: dict) -> str:
    return _local(p).strftime("%Y-%m-%d")


def _yday(p: dict) -> str:
    return (_local(p) - timedelta(days=1)).strftime("%Y-%m-%d")


def day_q(p: dict) -> dict:
    """Visites du jour + visites d'hier pas encore parties (passage de minuit)."""
    return {"$or": [{"date": _today(p)}, {"date": _yday(p), "status": {"$nin": ["a_venir", "parti", "parti_avant_la_fin"]}}]}


VISIT_LINKED = ("clinic_requests", "clinic_consults", "clinic_alerts", "clinic_dispatches", "clinic_billing", "clinic_followups", "clinic_vitals")


async def remove_visit(vid: str) -> str:
    """Seul chemin de suppression d'une visite : refusée (archivage) si un document signé existe."""
    if await db.prescriptions.count_documents({"clinic_visit_id": vid}) or await db.medical_reports.count_documents({"clinic_visit_id": vid}):
        await db.clinic_visits.update_one({"id": vid}, {"$set": {"archived": True, "active": False}})
        return "archived"
    for c in VISIT_LINKED:
        await db[c].delete_many({"visit_id": vid})
    await db.clinic_visits.delete_one({"id": vid})
    return "deleted"



def _role_label(p: dict) -> str:
    return ", ".join(ROLE_LABELS[r] for r in p["roles"])


def _event(p: dict, status: str) -> dict:
    return {"status": status, "at": datetime.now(timezone.utc).isoformat(), "by": p["user_id"],
            "by_name": p["user"].get("name"), "role": _role_label(p)}


def _out(v: dict, p: dict) -> dict:
    """Projection fermée : le motif n'est montré qu'aux soignants."""
    keys = ("id", "patient_id", "patient_name", "ds_code", "phone", "date", "time", "doctor_user_id", "doctor_name", "status",
            "tracking_number", "kind", "appointment_id", "arrived_at", "sent_to_nurse_at", "history", "created_at",
            "direct_to_doctor", "direct_by_name", "direct_at")
    out = {k: v.get(k) for k in keys}
    out["patient_name"] = title_name(v.get("patient_name"))
    out["status_label"] = VISIT_LABELS.get(v["status"], v["status"])
    out["yesterday"] = (v.get("date") or "") < _today(p)
    out["kind_label"] = KINDS.get(v.get("kind"), "")
    roles = set(active_roles(p["roles"], p["modules"]))
    cov = v.get("coverage") or {}
    if roles & ACCUEIL_VIEW:
        out["coverage"] = cov or None
    if roles & MEDICAL_VIEW:
        out["motif"] = v.get("motif") or ""
        out["insured"] = bool(cov.get("insurer") or cov.get("insured_number"))
    return out


async def _patient(pid: str) -> dict:
    u = await db.users.find_one({"_id": ObjectId(pid), "role": "patient"}, {"name": 1, "ds_code": 1, "phone": 1}) if ObjectId.is_valid(pid) else None
    if not u:
        raise HTTPException(404, "Patient introuvable.")
    if not u.get("ds_code"):
        from routers.patients import ensure_codes
        await ensure_codes([u["_id"]])
        u = await db.users.find_one({"_id": u["_id"]}, {"name": 1, "ds_code": 1, "phone": 1})
    return u


async def _medecins(p: dict) -> list[dict]:
    ms = await p["repo"].find("clinic_members", {"status": "ACTIVE", "roles": "medecin"}).to_list(200)
    return [{"user_id": m["user_id"], "name": m["name"]} for m in ms]


async def _sync_appointments(p: dict, day: str) -> None:
    """Rendez-vous du jour des médecins de la clinique (agenda existant) : une visite « à venir » par rendez-vous."""
    meds = {m["user_id"]: m["name"] for m in await _medecins(p)}
    profiles = await db.doctors.find({"user_id": {"$in": list(meds)}}, {"_id": 0, "id": 1, "user_id": 1}).to_list(200)
    by_profile = {d["id"]: d["user_id"] for d in profiles}
    appts = await db.appointments.find({"$or": [{"doctor_id": {"$in": list(by_profile)}}, {"clinic_id": p["clinic_id"], "doctor_user_id": {"$in": list(meds)}}], "date": day,
                                        "status": {"$nin": ["CANCELLED", "RESCHEDULED", "NO_SHOW"]}},
                                       {"_id": 0, "id": 1, "doctor_id": 1, "doctor_user_id": 1, "patient_id": 1, "patient_name": 1, "start_time": 1}).to_list(500)
    for a in appts:
        if await p["repo"].find_one("clinic_visits", {"appointment_id": a["id"]}, {"id": 1}):
            continue
        try:
            u = await _patient(a["patient_id"])
        except HTTPException:
            continue
        duid = by_profile.get(a.get("doctor_id")) or a.get("doctor_user_id")
        if duid not in meds:
            continue
        try:
            await p["repo"].insert("clinic_visits", {
                "id": str(uuid.uuid4()), "patient_id": a["patient_id"], "patient_name": u.get("name") or a.get("patient_name"),
                "ds_code": u.get("ds_code"), "phone": u.get("phone"), "date": day, "time": a.get("start_time"),
                "doctor_user_id": duid, "doctor_name": meds[duid], "status": "a_venir", "active": True, "kind": "rdv",
                "appointment_id": a["id"], "motif": "", "history": [], "created_at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            continue


@router.get("/visits")
async def list_visits(status: str | None = Query(None), p: dict = Depends(clinic_access("tracking", "r"))):
    day = _today(p)
    await _sync_appointments(p, day)
    rows = await p["repo"].find("clinic_visits", day_q(p)).sort([("date", 1), ("time", 1), ("created_at", 1)]).to_list(1000)
    counts = {s: 0 for s in VISIT_STATUSES}
    for v in rows:
        counts[v["status"]] += 1
    shown = [v for v in rows if not status or v["status"] == status]
    return {"date": day, "items": [_out(v, p) for v in shown], "counts": counts, "total": len(rows),
            "labels": VISIT_LABELS, "doctors": await _medecins(p), "can_write": can(p["roles"], p["modules"], "tracking", "w"), "nursing": bool(p["modules"].get("nursing"))}


def _norm_phone(q: str) -> str | None:
    d = re.sub(r"\D", "", q)
    if len(d) == 9:
        return "+224" + d
    if len(d) >= 11:
        return "+" + d
    return None


@router.get("/patients/search")
async def search_patients(q: str = Query(min_length=2, max_length=80), p: dict = Depends(clinic_access("identity", "r"))):
    """Nom (patients déjà venus dans la clinique), DS-ID ou téléphone exacts. Aucune donnée médicale."""
    q = q.strip()
    if re.fullmatch(r"(?i)ds-?\d{1,6}", q):
        n = int(re.sub(r"\D", "", q))
        query = {"ds_code": f"DS-{n:04d}"}
    elif _norm_phone(q):
        query = {"$or": [{"phone": _norm_phone(q)}, {"login_phone": _norm_phone(q)}]}
    else:
        ids = await db.clinic_visits.distinct("patient_id", {"clinic_id": p["clinic_id"]})
        ids += await db.users.distinct("_id", {"role": "patient", "created_in_clinic": p["clinic_id"]})
        prof = await db.doctors.distinct("id", {"user_id": {"$in": [m["user_id"] for m in await _medecins(p)]}})
        ids += await db.appointments.distinct("patient_id", {"doctor_id": {"$in": prof}})
        oids = [ObjectId(i) if isinstance(i, str) and ObjectId.is_valid(i) else i for i in ids]
        query = {"_id": {"$in": oids}, "name": {"$regex": re.escape(q), "$options": "i"}}
    users = await db.users.find({**query, "role": "patient", "account_status": {"$ne": "DELETION_PENDING"}},
                                {"name": 1, "ds_code": 1, "phone": 1, "birth_date": 1}).limit(10).to_list(10)
    await audit(p["clinic_id"], p["user"], p["roles"], "Recherche de patient", f"{len(users)} résultat(s)")
    return {"items": [{"id": str(u["_id"]), "name": u.get("name"), "ds_code": u.get("ds_code"), "phone": u.get("phone"),
                       "birth_year": (u.get("birth_date") or "")[:4]} for u in users]}


class NewPatientIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    phone: str = Field(min_length=8, max_length=20)
    birth_date: str | None = Field(default=None, max_length=10)
    sex: str | None = Field(default=None, pattern="^(F|M)$")
    idempotency_key: str = Field(min_length=8, max_length=80)


@router.post("/patients")
async def create_patient(body: NewPatientIn, p: dict = Depends(clinic_access("identity", "w"))):
    phone = _norm_phone(body.phone)
    if not phone:
        raise HTTPException(400, "Numéro de téléphone invalide.")
    same = await db.users.find_one({"role": "patient", "clinic_idem": f"{p['clinic_id']}:{body.idempotency_key}"}, {"_id": 1})
    if same:
        return {"id": str(same["_id"]), "created": False}
    if await db.users.find_one({"$or": [{"phone": phone}, {"login_phone": phone}]}, {"_id": 1}):
        raise HTTPException(409, "Un patient existe déjà avec ce numéro : recherchez-le avant de créer une fiche.")
    res = await db.users.insert_one({"name": body.name.strip(), "phone": phone, "birth_date": body.birth_date, "sex": body.sex,
                                     "role": "patient", "walk_in": True, "created_by": p["user_id"], "created_in_clinic": p["clinic_id"],
                                     "clinic_idem": f"{p['clinic_id']}:{body.idempotency_key}", "email": f"walkin-{uuid.uuid4().hex}@sans-email.guidoc",
                                     "account_status": "ACTIVE", "token_version": 0, "created_at": datetime.now(timezone.utc).isoformat()})
    from routers.patients import ensure_codes
    await ensure_codes([res.inserted_id])
    await audit(p["clinic_id"], p["user"], p["roles"], "Fiche patient créée", body.name.strip())
    return {"id": str(res.inserted_id), "created": True}


class CoverageIn(BaseModel):
    """Prise en charge saisie à l'accueil (tout facultatif, aucune donnée médicale)."""
    insurer: str = Field(default="", max_length=80)
    insured_number: str = Field(default="", max_length=40)
    matricule: str = Field(default="", max_length=40)
    pec: bool = False
    pec_number: str = Field(default="", max_length=40)


def _coverage(c: CoverageIn | None) -> dict | None:
    if not c:
        return None
    d = {k: (x.strip() if isinstance(x, str) else x) for k, x in c.model_dump().items()}
    if not d["pec"]:
        d["pec_number"] = ""
    return d if any(d.values()) else None


class VisitIn(BaseModel):
    patient_id: str
    kind: str = Field(pattern="^(sans_rdv|labo_externe)$")
    doctor_user_id: str | None = None
    idempotency_key: str = Field(min_length=8, max_length=80)
    coverage: CoverageIn | None = None
    motif: str = Field(default="", max_length=200)


async def _arrive(p: dict, vid: str, cov: dict | None = None) -> dict:
    """Marquer arrivé : statut puis numéro AAMMJJ-NNN (séquence atomique par clinique et par jour, index unique)."""
    r = p["repo"]
    v = await r.update("clinic_visits", {"id": vid, "status": "a_venir"},
                       {"$set": {"status": "arrive", "arrived_at": datetime.now(timezone.utc).isoformat(), **({"coverage": cov} if cov else {})},
                        "$push": {"history": _event(p, "arrive")}})
    if not v:
        cur = await r.find_one("clinic_visits", {"id": vid})
        if not cur:
            raise HTTPException(404, "Visite introuvable.")
        for _ in range(10):  # clic simultané : on attend le numéro attribué par l'autre requête
            if cur["status"] != "arrive" or cur.get("tracking_number"):
                break
            await asyncio.sleep(0.1)
            cur = await r.find_one("clinic_visits", {"id": vid})
        if cur.get("tracking_number") and cur["status"] == "arrive":
            return cur
        msg = transition_denial(p["roles"], p["modules"], cur["status"], "arrive")
        raise HTTPException(409, msg or "Visite déjà en cours de traitement.")
    if not v.get("tracking_number"):
        day = _local(p).strftime("%y%m%d")
        c = await db.counters.find_one_and_update({"_id": f"clinic_visit:{p['clinic_id']}:{day}"}, {"$inc": {"seq": 1}},
                                                  upsert=True, return_document=True)
        v = await r.update("clinic_visits", {"id": vid, "tracking_number": {"$exists": False}},
                           {"$set": {"tracking_number": f"{day}-{c['seq']:03d}"}}) or await r.find_one("clinic_visits", {"id": vid})
    await audit(p["clinic_id"], p["user"], p["roles"], "Patient marqué arrivé", f"{v.get('patient_name')} · n° {v.get('tracking_number')}")
    if v.get("appointment_id"):
        await db.appointments.update_one({"id": v["appointment_id"], "status": {"$in": ["PENDING", "CONFIRMED"]}},
                                         {"$set": {"status": "ARRIVED", "arrived_at": v.get("arrived_at")}})
    return v


@router.post("/visits")
async def create_visit(body: VisitIn, p: dict = Depends(clinic_access("tracking", "w"))):
    r = p["repo"]
    if body.kind == "labo_externe" and not p["modules"].get("lab"):
        raise HTTPException(403, "Labo seul impossible : le module Laboratoire n'est pas activé pour cette clinique.")
    prev = await r.find_one("clinic_visits", {"idem_key": body.idempotency_key})
    if prev:
        return _out(prev, p)
    u = await _patient(body.patient_id)
    day = _today(p)
    if body.kind == "sans_rdv":
        await _sync_appointments(p, day)
    if await r.find_one("clinic_visits", {"patient_id": body.patient_id, "date": day, "active": True}, {"id": 1}):
        cur = await r.find_one("clinic_visits", {"patient_id": body.patient_id, "date": day, "active": True})
        if cur and cur.get("appointment_id") and cur["status"] == "a_venir":
            h, m = (cur.get("time") or "00:00")[:5].split(":")
            raise HTTPException(409, {"code": "has_appt", "visit_id": cur["id"], "time": cur.get("time"),
                                      "message": f"Ce patient a un rendez-vous aujourd'hui à {int(h)} h {m}."})
        raise HTTPException(409, ACTIVE_MSG)
    doctor_name = None
    if body.kind == "sans_rdv":
        meds = {m["user_id"]: m["name"] for m in await _medecins(p)}
        if body.doctor_user_id == "first" and meds:
            busy = {u: await r.count("clinic_visits", {"date": day, "doctor_user_id": u, "status": {"$in": ["arrive", "prepare", "en_consultation"]}}) for u in meds}
            body.doctor_user_id = min(busy, key=busy.get)
        if body.doctor_user_id not in meds:
            raise HTTPException(400, "Choisissez un médecin de la clinique.")
        doctor_name = meds[body.doctor_user_id]
    vid = str(uuid.uuid4())
    try:
        await r.insert("clinic_visits", {
            "id": vid, "patient_id": body.patient_id, "patient_name": u.get("name"), "ds_code": u.get("ds_code"), "phone": u.get("phone"),
            "date": day, "time": _local(p).strftime("%H:%M"), "doctor_user_id": body.doctor_user_id if body.kind == "sans_rdv" else None,
            "doctor_name": doctor_name, "status": "a_venir", "active": True, "kind": body.kind, "idem_key": body.idempotency_key,
            "motif": "Laboratoire (ordonnance externe)" if body.kind == "labo_externe" else (body.motif or "").strip(), "history": [],
            "created_at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        prev = await r.find_one("clinic_visits", {"idem_key": body.idempotency_key})
        if prev:
            return _out(prev, p)
        raise HTTPException(409, ACTIVE_MSG)
    await audit(p["clinic_id"], p["user"], p["roles"], "Visite créée", f"{u.get('name')} · {KINDS[body.kind]}")
    return _out(await _arrive(p, vid, _coverage(body.coverage)), p)


@router.post("/visits/{visit_id}/arrive")
async def arrive(visit_id: str, body: CoverageIn | None = None, p: dict = Depends(clinic_access("tracking", "w"))):
    return _out(await _arrive(p, visit_id, _coverage(body)), p)


class SendNurseIn(BaseModel):
    visit_id: str | None = None
    appointment_id: str | None = None
    patient_id: str | None = None
    doctor_id: str | None = None
    coverage: CoverageIn | None = None
    idempotency_key: str = Field(min_length=8, max_length=80)


@router.post("/visits/send-to-nurse")
async def send_to_nurse(body: SendNurseIn, p: dict = Depends(clinic_access("tracking", "w"))):
    """Accueil du cabinet : la visite clinique liée (rendez-vous, ou dossier sans rendez-vous) reçoit son numéro et entre dans la file de l'infirmier."""
    r = p["repo"]
    cov = _coverage(body.coverage)
    if body.visit_id:
        v = await r.find_one("clinic_visits", {"id": body.visit_id})
        if not v:
            raise HTTPException(404, "Visite introuvable.")
        if v["status"] == "a_venir":
            v = await _arrive(p, v["id"], cov)
        elif v["status"] != "arrive":
            raise HTTPException(409, "Ce patient a déjà quitté l'accueil.")
    elif body.appointment_id:
        await _sync_appointments(p, _today(p))
        v = await r.find_one("clinic_visits", {"appointment_id": body.appointment_id})
        if not v:
            raise HTTPException(404, "Ce rendez-vous n'est pas celui d'un médecin de la clinique.")
        if not cov:
            cov = (await db.users.find_one({"_id": ObjectId(v["patient_id"])}, {"coverage": 1}) or {}).get("coverage")
        if v["status"] == "a_venir":
            v = await _arrive(p, v["id"], cov)
    elif body.patient_id and body.doctor_id:
        d = await db.doctors.find_one({"id": body.doctor_id}, {"user_id": 1})
        if not cov and ObjectId.is_valid(body.patient_id):
            c = (await db.users.find_one({"_id": ObjectId(body.patient_id)}, {"coverage": 1}) or {}).get("coverage")
            cov = c
        out = await create_visit(VisitIn(patient_id=body.patient_id, kind="sans_rdv", doctor_user_id=(d or {}).get("user_id"),
                                         idempotency_key=body.idempotency_key, coverage=CoverageIn(**cov) if cov else None), p)
        v = await r.find_one("clinic_visits", {"id": out["id"]})
    else:
        raise HTTPException(400, "Indiquez le rendez-vous, ou le patient et le médecin.")
    if not v.get("sent_to_nurse_at"):
        v = await r.update("clinic_visits", {"id": v["id"]}, {"$set": {"sent_to_nurse_at": datetime.now(timezone.utc).isoformat()}})
        from routers.clinic_services import _notify
        nurses = await r.find("clinic_members", {"status": "ACTIVE", "roles": "infirmier"}, {"user_id": 1}).to_list(100)
        await _notify([n["user_id"] for n in nurses], "DocSoins Clinique", f"Patient n° {v.get('tracking_number')} à préparer (envoyé par l'accueil)")
        await audit(p["clinic_id"], p["user"], p["roles"], "Patient envoyé à l'infirmier", f"n° {v.get('tracking_number')}")
    return _out(v, p)


@router.post("/visits/{visit_id}/to-doctor")
async def send_to_doctor(visit_id: str, p: dict = Depends(clinic_access("tracking", "w"))):
    """Accueil : envoi direct au médecin, sans préparation infirmière (les soins prescrits plus tard restent obligatoires)."""
    r = p["repo"]
    v = await r.find_one("clinic_visits", {"id": visit_id})
    if not v:
        raise HTTPException(404, "Visite introuvable.")
    if v.get("sent_to_nurse_at"):
        raise HTTPException(409, "Ce patient est déjà chez l'infirmier : le médecin le recevra quand l'infirmier l'enverra.")
    if v["status"] == "a_venir":
        v = await _arrive(p, visit_id)
    if v["status"] != "arrive":
        raise HTTPException(409, "Ce patient a déjà quitté l'accueil.")
    at = _local(p)
    v = await r.update("clinic_visits", {"id": visit_id, "status": "arrive", "sent_to_nurse_at": None}, {"$set": {"status": "prepare", "direct_to_doctor": True, "direct_by_name": p["user"].get("name"),
                                                              "direct_at": datetime.now(timezone.utc).isoformat()},
                                                     "$push": {"history": {**_event(p, "prepare"), "note": "Envoyé directement au médecin"}}})
    if not v:
        raise HTTPException(409, "Ce patient vient d'être envoyé ailleurs : actualisez la liste.")
    from routers.clinic_services import _notify
    if v.get("doctor_user_id"):
        await _notify([v["doctor_user_id"]], "DocSoins Clinique", f"Patient n° {v.get('tracking_number')} prêt (envoyé directement par l'accueil)")
    await audit(p["clinic_id"], p["user"], p["roles"], "Patient envoyé directement au médecin",
                f"n° {v.get('tracking_number')} · Envoyé directement au médecin par {p['user'].get('name')} à {at.hour} h {at.minute:02d}")
    return _out(v, p)


class StatusIn(BaseModel):
    status: str


@router.post("/visits/{visit_id}/status")
async def change_status(visit_id: str, body: StatusIn, p: dict = Depends(clinic_access("statuses", "w"))):
    if body.status not in VISIT_STATUSES:
        raise HTTPException(400, "Statut inconnu.")
    if body.status == "arrive":
        return _out(await _arrive(p, visit_id), p)
    r = p["repo"]
    cur = await r.find_one("clinic_visits", {"id": visit_id})
    if not cur:
        raise HTTPException(404, "Visite introuvable.")
    if cur["status"] == body.status:
        return _out(cur, p)
    msg = transition_denial(p["roles"], p["modules"], cur["status"], body.status)
    if msg:
        await audit(p["clinic_id"], p["user"], p["roles"], "Changement de statut refusé", f"{VISIT_LABELS[cur['status']]} vers {VISIT_LABELS[body.status]}")
        raise HTTPException(409 if "impossible" in msg else 403, msg)
    v = await r.update("clinic_visits", {"id": visit_id, "status": cur["status"]},
                       {"$set": {"status": body.status, "active": body.status not in CLOSED_STATUSES}, "$push": {"history": _event(p, body.status)}})
    if not v:
        raise HTTPException(409, "La visite vient d'être modifiée : rechargez la liste.")
    await audit(p["clinic_id"], p["user"], p["roles"], "Statut de visite modifié",
                f"{v.get('patient_name')} · {VISIT_LABELS[cur['status']]} vers {VISIT_LABELS[body.status]}")
    if body.status == "parti":
        from routers.clinic_loop import track_pending
        await track_pending(p, v)
    if body.status in ("termine", "parti") and v.get("appointment_id"):
        await db.appointments.update_one({"id": v["appointment_id"], "status": {"$in": ["PENDING", "CONFIRMED", "ARRIVED", "IN_PROGRESS"]}},
                                         {"$set": {"status": "COMPLETED", "completed_at": datetime.now(timezone.utc).isoformat()}})
    return _out(v, p)


@router.get("/visits/{visit_id}/ticket")
async def ticket(visit_id: str, p: dict = Depends(clinic_access("tracking", "r"))):
    v = await p["repo"].find_one("clinic_visits", {"id": visit_id})
    if not v:
        raise HTTPException(404, "Visite introuvable.")
    if not v.get("tracking_number"):
        raise HTTPException(409, "Marquez d'abord le patient arrivé.")
    at = datetime.fromisoformat(v["arrived_at"]).astimezone(ZoneInfo(p["clinic"].get("timezone") or "Africa/Conakry"))
    await audit(p["clinic_id"], p["user"], p["roles"], "Ticket imprimé", f"n° {v['tracking_number']}")
    return {"tracking_number": v["tracking_number"], "clinic_name": p["clinic"]["name"], "date": at.strftime("%d/%m/%Y"),
            "time": f"{at.hour} h {at.minute:02d}"}
