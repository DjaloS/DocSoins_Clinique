"""Recherche et création de fiches patients par le personnel (médecin, secrétariat)."""
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field

from database import db
from auth import require_roles, hash_password
from cabinet import assert_cabinet, scope_doctor_filter, cabinet_doctor_ids
from djomy import GN_PHONE
from security import decrypt_json
from care import doctor_profile_id, assert_care
from typing import Literal
from routers.audit import log_admin_action

router = APIRouter(prefix="/api/patients", tags=["patients"])
STAFF = ("doctor", "secretary", "admin")
SEARCHERS = ("doctor", "secretary")
DATE_RE = r"^\d{4}-\d{2}-\d{2}$"
LOOKUP_LIMIT = 20


def mask_name(u: dict) -> str:
    """« Mariama C. » : prénom + initiale du nom, rien d'autre."""
    parts = (u.get("name") or "").split()
    if not parts:
        return "Patient"
    return parts[0].capitalize() + (f" {parts[-1][0].upper()}." if len(parts) > 1 else "")


def _who(user: dict) -> str:
    return f"{user.get('name') or user.get('email')} ({'médecin' if user['role'] == 'doctor' else 'secrétariat'})"


async def followed_patient_ids(user: dict) -> set[str]:
    """Patients déjà suivis par le cabinet : rendez-vous, consultation, ordonnance, compte rendu, création ou accès accordé."""
    ids = await cabinet_doctor_ids(user) or []
    doc_users = [d["user_id"] async for d in db.doctors.find({"id": {"$in": ids}, "user_id": {"$ne": None}}, {"user_id": 1})]
    staff = doc_users + [str(user["_id"])]
    if user.get("clinic_id"):
        staff += [str(s["_id"]) async for s in db.users.find({"role": "secretary", "clinic_id": user["clinic_id"]}, {"_id": 1})]
    pids = set(await db.appointments.distinct("patient_id", {"doctor_id": {"$in": ids}}))
    pids |= set(await db.consultations.distinct("patient_id", {"doctor_user_id": {"$in": doc_users}}))
    pids |= set(await db.prescriptions.distinct("patient_id", {"doctor_id": {"$in": doc_users}}))
    pids |= set(await db.medical_reports.distinct("patient_id", {"doctor_user_id": {"$in": doc_users}}))
    pids |= set(await db.record_shares.distinct("patient_id", {"doctor_id": {"$in": ids}, "active": True}))
    pids |= {str(u["_id"]) async for u in db.users.find({"role": "patient", "$or": [{"managed_doctor_id": {"$in": ids}},
                                                                                    {"created_by": {"$in": staff}}]}, {"_id": 1})}
    return pids


async def can_book(user: dict, patient_id: str) -> bool:
    """Rendez-vous créé par le cabinet : patient déjà suivi, ou trouvé par téléphone/e-mail exact dans les dernières 24 h."""
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    if await db.patient_lookups.find_one({"user_id": str(user["_id"]), "found_id": patient_id, "at": {"$gt": since}}):
        return True
    return patient_id in await followed_patient_ids(user)


def _exact_query(phone: str, email: str) -> dict | None:
    if email.strip():
        e = email.strip().lower()
        return None if e.endswith("@sans-email.guidoc") else {"email": e}
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 12 and digits.startswith("224"):
        digits = digits[3:]
    if len(digits) != 9:
        return None
    return {"phone": {"$regex": r"^\D*(?:224)?\D*" + r"\D*".join(digits) + r"\D*$"}}


async def exact_lookup(user: dict, phone: str = "", email: str = "") -> dict | None:
    """Téléphone ou e-mail EXACT, 20 recherches / heure / utilisateur, chaque recherche journalisée."""
    uid = str(user["_id"])
    kind = "e-mail" if email.strip() else "téléphone"
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    if await db.patient_lookups.count_documents({"user_id": uid, "at": {"$gt": since}}) >= LOOKUP_LIMIT:
        if not await db.admin_audit_logs.find_one({"action_type": "SEARCH_LIMIT", "actor_id": uid, "created_at": {"$gt": since}}):
            await log_admin_action(uid, "SEARCH_LIMIT", None, f"{_who(user)} a dépassé {LOOKUP_LIMIT} recherches par téléphone ou e-mail en 1 h : recherches bloquées pendant 1 h.")
        raise HTTPException(429, "Trop de recherches par téléphone ou e-mail : réessayez dans une heure.")
    q = _exact_query(phone, email)
    found = await db.users.find_one({"role": "patient", "account_status": {"$ne": "DELETION_PENDING"}, **q}) if q else None
    await db.patient_lookups.insert_one({"user_id": uid, "kind": kind, "found_id": str(found["_id"]) if found else None,
                                         "at": datetime.now(timezone.utc).isoformat()})
    await log_admin_action(uid, "PATIENT_SEARCH", str(found["_id"]) if found else None,
                           f"{_who(user)} : recherche par {kind} exact, {'patient trouvé' if found else 'aucun résultat'}")
    return found


def _public(u: dict) -> dict:
    return {
        "id": str(u["_id"]),
        "name": u.get("name"),
        "phone": u.get("phone"),
        "birth_date": u.get("birth_date"),
        "sex": u.get("sex"),
        "email": None if u.get("walk_in") else u.get("email"),
    }


class SexIn(BaseModel):
    sex: Literal["F", "M"]


@router.patch("/{patient_id}/sex")
async def update_sex(patient_id: str, body: SexIn, user: dict = Depends(require_roles("doctor"))):
    """Sexe du patient (bandeau de consultation) : médecin ayant un lien de soin."""
    await assert_care(user, patient_id, log=False)
    prev = await db.users.find_one({"_id": ObjectId(patient_id)}, {"sex": 1})
    await db.users.update_one({"_id": ObjectId(patient_id), "role": "patient"}, {"$set": {"sex": body.sex}})
    if (prev or {}).get("sex") != body.sex:
        from security import encrypt_json
        await db.record_history.insert_one({"id": str(uuid.uuid4()), "patient_id": patient_id, "at": datetime.now(timezone.utc).isoformat(), "by": str(user["_id"]),
                                            "by_name": user.get("name"), "fields": ["sex"], "enc": encrypt_json({"sex": {"old": (prev or {}).get("sex"), "new": body.sex}})})
    return {"patient_id": patient_id, "sex": body.sex}


def _mask(phone: str | None) -> str:
    d = re.sub(r"\D", "", phone or "")
    if d.startswith("224") and len(d) > 9:
        d = d[3:]
    return f"{d[:3]} •• •• {d[-2:]}" if len(d) >= 6 else ""


@router.get("/mine")
async def my_patients(doctor_id: str | None = None, q: str = "", filter: str = "all", skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50),
                      user: dict = Depends(require_roles(*SEARCHERS))):
    """Patients ayant un dossier dans le cabinet (rendez-vous), triés par dernière visite. Informations administratives seulement."""
    scope = await scope_doctor_filter(user, None if user["role"] == "doctor" else doctor_id)
    if user["role"] == "doctor":
        my = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1})
        scope = {"doctor_id": my["id"] if my else "__none__"}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # Dernière visite = dernière visite réellement commencée ou terminée (pas un simple RDV).
    rows = await db.appointments.aggregate([
        {"$match": {**scope, "patient_id": {"$nin": [None, ""]}, "status": {"$nin": ["PENDING_PAYMENT", "EXPIRED"]}}},
        {"$group": {"_id": "$patient_id",
                    "last": {"$max": {"$cond": [{"$eq": ["$status", "COMPLETED"]}, "$date", None]}},
                    "next": {"$min": {"$cond": [{"$and": [{"$gte": ["$date", today]}, {"$in": ["$status", ["PENDING", "CONFIRMED"]]}]}, {"$concat": ["$date", "T", "$start_time"]}, None]}},
                    "name": {"$last": "$patient_name"}}},
    ]).to_list(5000)
    # Clinique : les patients reçus sans rendez-vous font aussi partie des patients.
    docs = await db.doctors.find({"id": scope.get("doctor_id")} if scope.get("doctor_id") else {}, {"_id": 0, "user_id": 1}).to_list(200)
    seen = {r["_id"]: r for r in rows}
    async for v in db.clinic_visits.find({"doctor_user_id": {"$in": [d["user_id"] for d in docs if d.get("user_id")]},
                                          "status": {"$nin": ["a_venir", "arrive", "prepare", "pret", "absent", "annule"]}},
                                         {"_id": 0, "patient_id": 1, "patient_name": 1, "date": 1, "kind": 1}).sort("date", -1):
        pid_ = v.get("patient_id")
        if not pid_:
            continue
        if pid_ in seen:
            seen[pid_]["last"] = max(seen[pid_]["last"] or "", v["date"])
        elif v.get("kind") == "sans_rdv":
            seen[pid_] = {"_id": pid_, "last": v["date"], "next": None, "name": v.get("patient_name")}
            rows.append(seen[pid_])
    ids = [ObjectId(r["_id"]) for r in rows if ObjectId.is_valid(r["_id"])]
    await ensure_codes(ids)
    users = {str(u["_id"]): u for u in await db.users.find({"_id": {"$in": ids}}, {"name": 1, "phone": 1, "birth_date": 1, "birth_date_approx": 1, "ds_code": 1}).to_list(5000)}
    bal = await balances(scope)
    nxt = await next_appts(scope, today)
    soon = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    digits = re.sub(r"\D", "", q)
    needle = q.strip().lower()
    out = []
    counts = {"recent": 0, "upcoming": 0, "balance": 0}
    for r in rows:
        u = users.get(r["_id"], {})
        name, phone, birth = u.get("name") or r.get("name") or "", u.get("phone") or "", u.get("birth_date") or ""
        code = u.get("ds_code") or ""
        if needle:
            dob = f"{birth[8:10]}/{birth[5:7]}/{birth[:4]}" if birth else ""
            if needle not in name.lower() and needle not in code.lower() and not (digits and len(digits) >= 3 and (digits in re.sub(r"\D", "", phone) or digits in dob.replace("/", "") or digits in birth.replace("-", "") or (code and digits in code))):
                continue
        recent, upcoming, owes = bool(r["last"] and r["last"] >= soon), bool(nxt.get(r["_id"])), bal.get(r["_id"], 0) > 0
        counts["recent"] += recent
        counts["upcoming"] += upcoming
        counts["balance"] += owes
        if (filter == "recent" and not recent) or (filter == "upcoming" and not upcoming) or (filter == "balance" and not owes):
            continue
        out.append({"id": r["_id"], "name": name, "birth_date": birth or None, "birth_date_approx": bool(u.get("birth_date_approx")), "ds_code": code or None,
                    "phone_masked": _mask(phone), "last_visit": r["last"], "next_appointment": r["next"], "next": nxt.get(r["_id"]), "balance_gnf": bal.get(r["_id"], 0)})
    out.sort(key=lambda x: x["last_visit"] or "", reverse=True)
    return {"total": len(out), "items": out[skip: skip + limit], "has_more": skip + limit < len(out), "counts": counts}


NEXT_FIELDS = ("id", "date", "start_time", "status", "fee_gnf", "payment_status", "patient_id", "patient_name")


async def ensure_codes(ids: list) -> None:
    """Identifiant administratif DS-0001, attribué une fois par patient."""
    async for u in db.users.find({"_id": {"$in": ids}, "ds_code": {"$exists": False}}, {"_id": 1}).sort("created_at", 1):
        c = await db.counters.find_one_and_update({"_id": "ds_code"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
        await db.users.update_one({"_id": u["_id"], "ds_code": {"$exists": False}}, {"$set": {"ds_code": f"DS-{c['seq']:04d}"}})


async def balances(scope: dict, patient_id: str | None = None) -> dict:
    """Reste à payer par patient : rendez-vous vus non réglés, moins les paiements reçus."""
    q = {**scope, "status": {"$in": ["ARRIVED", "COMPLETED", "IN_PROGRESS"]}, "payment_status": {"$nin": ["PAID", "FREE"]}, "fee_gnf": {"$gt": 0}}
    if patient_id:
        q["patient_id"] = patient_id
    appts = await db.appointments.find(q, {"_id": 0, "id": 1, "patient_id": 1, "fee_gnf": 1}).to_list(5000)
    paid: dict = {}
    async for i in db.invoices.find({"appointment_id": {"$in": [a["id"] for a in appts]}, "status": "SUCCESSFUL"}, {"_id": 0, "appointment_id": 1, "amount_gnf": 1}):
        paid[i["appointment_id"]] = paid.get(i["appointment_id"], 0) + i["amount_gnf"]
    out: dict = {}
    for a in appts:
        out[a["patient_id"]] = out.get(a["patient_id"], 0) + max(a["fee_gnf"] - paid.get(a["id"], 0), 0)
    return out


async def next_appts(scope: dict, today: str) -> dict:
    """Rendez-vous du jour (quel que soit l'état) sinon prochain rendez-vous à venir, champs administratifs seulement."""
    items = await db.appointments.find({**scope, "date": {"$gte": today}, "status": {"$in": ["PENDING", "CONFIRMED", "ARRIVED", "IN_PROGRESS", "COMPLETED"]}},
                                       {"_id": 0, **{k: 1 for k in NEXT_FIELDS}, "doctor_user_id": 1}).sort([("date", 1), ("start_time", 1)]).to_list(5000)
    live = {(d.get("patient_id"), d.get("doctor_user_id")) async for d in db.consult_drafts.find({"patient_id": {"$in": [a["patient_id"] for a in items if a["date"] == today]}}, {"patient_id": 1, "doctor_user_id": 1})}
    out: dict = {}
    for a in items:
        if a["status"] == "COMPLETED" and a["date"] != today:
            continue
        cur = out.get(a["patient_id"])
        if cur and not (cur["date"] == today and cur["status"] == "COMPLETED" and a["status"] != "COMPLETED"):
            continue
        a["in_consultation"] = a["status"] in ("ARRIVED", "CONFIRMED", "PENDING") and (a["patient_id"], a.get("doctor_user_id")) in live
        out[a["patient_id"]] = {k: a.get(k) for k in (*NEXT_FIELDS, "in_consultation")}
    return out


@router.get("/search")
async def search(name: str = "", birth_date: str = "", phone: str = "", user: dict = Depends(require_roles(*SEARCHERS))):
    """Recherche par nom / date / téléphone partiel : uniquement parmi les patients déjà suivis par le cabinet."""
    tokens = [t for t in name.split() if t]
    digits = re.sub(r"\D", "", phone)
    if not tokens and not birth_date and len(digits) < 4:
        raise HTTPException(400, "Saisissez un nom, une date de naissance ou un téléphone (4 chiffres min.)")
    followed = [ObjectId(p) for p in await followed_patient_ids(user) if ObjectId.is_valid(p)]
    query: dict = {"role": "patient", "_id": {"$in": followed}, "account_status": {"$ne": "DELETION_PENDING"}}
    if tokens:
        query["$and"] = [{"name": {"$regex": re.escape(t), "$options": "i"}} for t in tokens]
    if birth_date:
        query["birth_date"] = birth_date
    if digits:
        query["phone"] = {"$regex": r"\D*".join(digits)}
    docs = await db.users.find(query).sort("name", 1).to_list(20)
    await log_admin_action(str(user["_id"]), "PATIENT_SEARCH", None,
                           f"{_who(user)} : recherche parmi les patients du cabinet, {len(docs)} résultat(s)")
    return {"items": [_public(d) for d in docs]}


@router.get("/lookup")
async def lookup(phone: str = "", email: str = "", user: dict = Depends(require_roles(*SEARCHERS))):
    """Nouveau patient : téléphone ou e-mail exact ; résultat réduit au prénom et à l'initiale du nom."""
    found = await exact_lookup(user, phone, email)
    return {"patient": await match_view(user, found) if found else None}


async def match_view(user: dict, found: dict) -> dict:
    """Patient déjà suivi par le cabinet : nom complet, identifiant, dernière visite. Sinon nom masqué."""
    pid = str(found["_id"])
    if pid not in await followed_patient_ids(user):
        return {"id": pid, "name": mask_name(found), "masked": True}
    await ensure_codes([found["_id"]])
    u = await db.users.find_one({"_id": found["_id"]}, {"ds_code": 1, "birth_date": 1})
    last = await db.appointments.find_one({**(await scope_doctor_filter(user, None)), "patient_id": pid, "status": {"$in": ["COMPLETED", "ARRIVED"]}},
                                          {"_id": 0, "date": 1}, sort=[("date", -1)])
    return {"id": pid, "name": found.get("name"), "masked": False, "ds_code": (u or {}).get("ds_code"), "birth_date": (u or {}).get("birth_date"),
            "phone_masked": _mask(found.get("phone")), "last_visit": (last or {}).get("date")}


class PatientIn(BaseModel):
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    birth_date: str = Field(pattern=DATE_RE)
    birth_date_approx: bool = False
    phone: str = Field(min_length=6)
    email: EmailStr | None = None
    sex: Literal["F", "M"] | None = None
    address: str | None = Field(default=None, max_length=200)
    coverage: dict | None = None

@router.post("")
async def create_patient(body: PatientIn, user: dict = Depends(require_roles(*STAFF))):
    if user["role"] in SEARCHERS:
        await reject_existing(user, body.phone, body.email)
    return _public(await insert_patient(body, user))


async def reject_existing(user: dict, phone: str, email: str | None, code: str = "PATIENT_EXISTS") -> None:
    """Téléphone ou e-mail déjà connu : pas de fiche en double, on propose « Prendre rendez-vous » (nom masqué)."""
    found = await exact_lookup(user, phone=phone)
    if not found and email:
        found = await exact_lookup(user, email=email)
    if found:
        raise HTTPException(409, {"code": code, "patient": await match_view(user, found),
                                  "message": "Ce patient a déjà une fiche DocSoins (même téléphone ou e-mail)."})


async def insert_patient(body: PatientIn, user: dict, doctor_id: str | None = None) -> dict:
    name = f"{body.first_name.strip()} {body.last_name.strip()}"
    dup = await db.users.find_one({"role": "patient", "birth_date": body.birth_date,
                                   "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}})
    if dup:
        raise HTTPException(409, "Un patient avec ce nom et cette date de naissance existe déjà")
    email = body.email.lower() if body.email else f"patient-{uuid.uuid4().hex[:12]}@sans-email.guidoc"
    if body.email and await db.users.find_one({"email": email}):
        raise HTTPException(400, "Cet e-mail est déjà utilisé")
    doc = {
        "email": email,
        "password_hash": hash_password(secrets.token_urlsafe(24)),
        "name": name,
        "phone": body.phone,
        "birth_date": body.birth_date,
        "birth_date_approx": body.birth_date_approx,
        "sex": body.sex,
        **({"address": body.address.strip()} if body.address and body.address.strip() else {}),
        **({"coverage": {k: str(body.coverage.get(k) or "")[:80] if k != "pec" else bool(body.coverage.get(k)) for k in ("insurer", "insured_number", "matricule", "pec", "pec_number")}}
           if body.coverage and any(body.coverage.values()) else {}),
        "role": "patient",
        "walk_in": True,
        "created_by": str(user["_id"]),
        "managed_doctor_id": doctor_id or (await doctor_profile_id(user) if user["role"] == "doctor" else None),
        "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


class PhoneIn(BaseModel):
    phone: str


@router.patch("/{patient_id}/phone")
async def update_phone(patient_id: str, body: PhoneIn, user: dict = Depends(require_roles(*STAFF))):
    """Correction du numéro après un SMS non distribué, limitée aux patients du cabinet."""
    m = GN_PHONE.match(re.sub(r"[\s().+-]", "", body.phone or ""))
    if not m:
        raise HTTPException(400, "Numéro guinéen invalide (6XX XX XX XX)")
    phone = "+224" + m.group(1)
    if not await db.appointments.find_one({"patient_id": patient_id, **(await scope_doctor_filter(user, None))}):
        raise HTTPException(403, "Patient hors de votre cabinet")
    if not ObjectId.is_valid(patient_id):
        raise HTTPException(404, "Patient introuvable")
    await db.users.update_one({"_id": ObjectId(patient_id), "role": "patient"}, {"$set": {"phone": phone}})
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    await db.appointments.update_many({"patient_id": patient_id, "date": {"$gte": today}},
                                      {"$set": {"patient_phone": phone}, "$unset": {"sms_status": "", "sms_message_id": ""}})
    return {"patient_id": patient_id, "phone": phone}


@router.get("/{patient_id}/history")
async def history(patient_id: str, doctor_id: str = "", user: dict = Depends(require_roles(*STAFF))):
    role = user["role"]
    if role == "doctor":
        doc = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1, "user_id": 1})
    else:
        if not doctor_id:
            raise HTTPException(400, "Cabinet requis")
        await assert_cabinet(user, doctor_id)
        doc = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "id": 1, "user_id": 1})
    if not doc:
        raise HTTPException(404, "Cabinet introuvable")
    scope = {"patient_id": patient_id, "doctor_id": doc["id"]}
    appts = await db.appointments.find(scope, {"_id": 0, "id": 1, "date": 1, "start_time": 1, "mode": 1, "status": 1,
                                               "payment_status": 1, "fee_gnf": 1, "doctor_name": 1, "last_delivery": 1}
                                       ).sort([("date", -1), ("start_time", -1)]).to_list(5)
    invoices = await db.invoices.find(scope, {"_id": 0, "id": 1, "reference": 1, "date": 1, "method": 1,
                                              "amount_gnf": 1, "status": 1}).sort("created_at", -1).to_list(5)
    result = {"appointments": appts, "invoices": invoices, "prescriptions": None}
    if role == "doctor" and doc.get("user_id"):
        rx = await db.prescriptions.find({"patient_id": patient_id, "doctor_id": doc["user_id"]},
                                         {"_id": 0, "id": 1, "code": 1, "created_at": 1, "encrypted_items": 1, "doctor_name": 1}
                                         ).sort("created_at", -1).to_list(5)
        for p in rx:
            p["items"] = decrypt_json(p.pop("encrypted_items", None)) or []
        result["prescriptions"] = rx
    return result


@router.get("/{patient_id}/identity")
async def identity(patient_id: str, user: dict = Depends(require_roles(*STAFF))):
    """Identité administrative et paiements du patient pour la fiche (aucun contenu médical)."""
    scope = await scope_doctor_filter(user, None)
    if not ObjectId.is_valid(patient_id) or not await db.appointments.find_one({**scope, "patient_id": patient_id}, {"_id": 1}):
        raise HTTPException(404, "Patient introuvable dans votre cabinet")
    await ensure_codes([ObjectId(patient_id)])
    u = await db.users.find_one({"_id": ObjectId(patient_id)}, {"name": 1, "birth_date": 1, "birth_date_approx": 1, "sex": 1, "phone": 1, "ds_code": 1})
    inv = await db.invoices.find({**scope, "patient_id": patient_id}, {"_id": 0, "id": 1, "reference": 1, "date": 1, "method": 1, "amount_gnf": 1,
                                                                   "status": 1, "paid_at": 1, "appointment_id": 1}).sort("created_at", -1).to_list(100)
    note = await db.patient_admin_notes.find_one({"patient_id": patient_id, "scope": _note_scope(user)}, {"_id": 0, "text": 1})
    phone = (u or {}).get("phone") or ((await db.clinic_visits.find_one({"patient_id": patient_id, "phone": {"$nin": [None, ""]}}, {"phone": 1}, sort=[("created_at", -1)])) or {}).get("phone")
    return {"id": patient_id, "name": (u or {}).get("name"), "birth_date": (u or {}).get("birth_date"), "birth_date_approx": (u or {}).get("birth_date_approx"),
            "sex": (u or {}).get("sex"), "phone_masked": _mask(phone), "invoices": inv,
            "phone": phone, "ds_code": (u or {}).get("ds_code"), "admin_note": (note or {}).get("text", ""),
            "balance_gnf": (await balances(scope, patient_id)).get(patient_id, 0)}


def _note_scope(user: dict) -> str:
    return user.get("clinic_id") or str(user["_id"])


class NoteIn(BaseModel):
    text: str = Field("", max_length=300)


@router.put("/{patient_id}/admin-note")
async def admin_note(patient_id: str, body: NoteIn, user: dict = Depends(require_roles(*SEARCHERS))):
    """Note administrative du cabinet (jamais médicale)."""
    if not await db.appointments.find_one({**(await scope_doctor_filter(user, None)), "patient_id": patient_id}, {"_id": 1}):
        raise HTTPException(404, "Patient introuvable dans votre cabinet")
    await db.patient_admin_notes.update_one({"patient_id": patient_id, "scope": _note_scope(user)},
                                            {"$set": {"text": body.text.strip(), "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    return {"text": body.text.strip()}
