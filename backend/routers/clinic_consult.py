"""DocSoins Clinique (étape C) : consultation du médecin, prescription en trois colonnes, demandes de service, suivi et échanges."""
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from clinic_catalogs import ensure_catalogs, norm, search
from clinic_permissions import REQUEST_LABELS, REQUEST_TRANSITIONS, ROLE_LABELS, SERVICES, can, denial, title_name
from database import db
from routers.clinic_mode import audit, clinic_access
from routers.clinic_visits import StatusIn, _out, change_status
from security import decrypt_json, encrypt_json

router = APIRouter(prefix="/api/clinic", tags=["clinic-consult"])
QUEUE = ("arrive", "prepare", "retour_medecin", "services_en_cours", "en_consultation")
ALLERGY_REASONS = ("Allergie ancienne non confirmée", "Pas d'alternative", "Autre raison médicale")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def exam_number(p: dict) -> str:
    """N° d'examen AAAAMM/0001 : compteur atomique par clinique et par mois (aucun doublon, même en simultané)."""
    from pymongo import ReturnDocument
    from routers.clinic_visits import _local
    ym = _local(p).strftime("%Y%m")
    c = await db.clinic_counters.find_one_and_update({"_id": f"{p['clinic_id']}:lab:{ym}"}, {"$inc": {"n": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"{ym}/{c['n']:04d}"


async def ensure_consult_indexes() -> None:
    await db.clinic_catalog.create_index([("clinic_id", 1), ("kind", 1)])
    await db.clinic_requests.create_index([("clinic_id", 1), ("service", 1), ("status", 1)])
    await db.clinic_requests.create_index([("clinic_id", 1), ("visit_id", 1)])
    await db.clinic_dispatches.create_index([("clinic_id", 1), ("idem_key", 1)], unique=True)


def _who(p: dict) -> dict:
    return {"by": p["user_id"], "by_name": p["user"].get("name"), "role": ", ".join(ROLE_LABELS[r] for r in p["roles"]), "at": _now()}


async def _visit(p: dict, vid: str) -> dict:
    v = await p["repo"].find_one("clinic_visits", {"id": vid})
    if not v:
        raise HTTPException(404, "Visite introuvable.")
    return v


async def _allergies(patient_id: str) -> tuple[list, bool]:
    """Allergies (champ limité, toujours visible du médecin pour la sécurité)."""
    from routers.records import clean_allergies, dec_fields
    doc = await db.patient_records.find_one({"patient_id": patient_id}, {"fields": 1})
    data = dec_fields((doc or {}).get("fields"), ("allergies", "no_known_allergy"))
    real, none = clean_allergies(data.get("allergies"))
    return real, not real and (bool(data.get("no_known_allergy")) or none)


def _req_out(r: dict) -> dict:
    out = {k: r.get(k) for k in ("id", "visit_id", "tracking_number", "patient_name", "service", "priority", "status", "version",
                                 "history", "by_name", "created_at", "dispatch_id", "prescription_id", "prescription_code")}
    out["lines"] = decrypt_json(r.get("lines")) or []
    out["patient_name"] = title_name(r.get("patient_name"))
    out["note"] = decrypt_json(r.get("note")) or ""
    out["status_label"] = REQUEST_LABELS[r["status"]]
    out["comments"] = [{**{k: c.get(k) for k in ("id", "line_id", "by_name", "role", "at", "from_service")}, "text": decrypt_json(c["text"])}
                       for c in r.get("comments", [])]
    names = {li["id"]: li.get("equivalent_of") or li["name"] for li in out["lines"]}
    out["proposals"] = [{"line_id": lid, "line_name": names.get(lid), **proposal_out(d["proposal"])}
                        for lid, d in (r.get("dispensing") or {}).items() if d.get("proposal")]
    out["doses"] = [{k: d.get(k) for k in ("line_id", "time", "status", "reason", "by_name", "at")} for d in r.get("doses", [])]
    out["dispensing"] = {lid: {k: d.get(k) for k in ("state", "delivered", "reason", "equivalent")} for lid, d in (r.get("dispensing") or {}).items()}
    out["undone_reason"] = decrypt_json(r.get("undone_reason")) or ""
    out["exam_number"] = r.get("exam_number")
    return out


def proposal_out(prop: dict | None) -> dict | None:
    """Proposition d'équivalent de la pharmacie (produit et raison chiffrés en base)."""
    if not prop:
        return None
    return {**{k: prop.get(k) for k in ("id", "state", "by_name", "at", "decided_by_name", "decided_at")},
            "product": decrypt_json(prop["product"]), "reason": decrypt_json(prop.get("reason")) or "",
            "state_label": {"pending": "En attente du médecin", "accepted": "Équivalent accepté", "kept": "Produit prescrit gardé"}[prop["state"]]}


# ---------- Salle d'attente et consultation ----------

@router.get("/doctor/queue")
async def queue(p: dict = Depends(clinic_access("service_requests", "w"))):
    rows = await p["repo"].find("clinic_visits", {"active": True, "status": {"$in": list(QUEUE)},
                                                  "$or": [{"doctor_user_id": p["user_id"]}, {"doctor_user_id": None, "kind": {"$ne": "labo_externe"}},
                                                          {"status": "retour_medecin"}]}).to_list(300)
    if p["modules"].get("nursing"):
        rows = [v for v in rows if v["status"] != "arrive"]
    uniq: dict[str, dict] = {}
    for v in sorted(rows, key=lambda v: v.get("tracking_number") or "", reverse=True):
        uniq.setdefault(v["patient_id"], v)
    rows = sorted(uniq.values(), key=lambda v: v.get("tracking_number") or "z")
    reqs = await db.clinic_requests.find({"clinic_id": p["clinic_id"], "visit_id": {"$in": [v["id"] for v in rows]}, "status": {"$ne": "annulee"}},
                                         {"visit_id": 1, "service": 1, "status": 1}).to_list(2000)
    label = {"labo": "Laboratoire", "soins": "Soins infirmiers", "pharmacie": "Pharmacie"}
    items = []
    for v in rows:
        o = _out(v, p)
        o["requests"] = [{"service": label[r["service"]], "status_label": REQUEST_LABELS[r["status"]]} for r in reqs if r["visit_id"] == v["id"]]
        o["other_doctor"] = bool(v.get("doctor_user_id")) and v["doctor_user_id"] != p["user_id"]
        items.append(o)
    return {"items": items}


def _services_summary(reqs: list[dict]) -> dict:
    """Par visite : « Labo prêt · Soins en attente · Pharmacie délivrée » et s'il y a déjà au moins une réponse."""
    words = {"labo": ("Labo", {"prete": "prêt", "non_faite": "non réalisé"}), "soins": ("Soins", {"faite": "faits", "non_faite": "non réalisés"}),
             "pharmacie": ("Pharmacie", {"delivree": "délivrée", "non_faite": "non délivrée"})}
    per: dict = {}
    for r in reqs:
        per.setdefault(r["visit_id"], {}).setdefault(r["service"], []).append(r["status"])
    out = {}
    for vid, svc in per.items():
        parts, ready = [], False
        for k in ("labo", "soins", "pharmacie"):
            if k not in svc:
                continue
            name, m = words[k]
            done = [m[s] for s in svc[k] if s in m]
            if len(done) == len(svc[k]):
                ready = True
                parts.append(f"{name} {done[0]}")
            else:
                parts.append(f"{name} en attente")
        out[vid] = (" · ".join(parts), ready)
    return out


@router.get("/doctor/today")
async def doctor_today(p: dict = Depends(clinic_access("service_requests", "w"))):
    """Tuiles de l'écran Aujourd'hui du médecin en mode clinique, sans aucun montant."""
    from routers.clinic_visits import _today, day_q
    items = (await queue(p))["items"]
    mine = await p["repo"].find("clinic_visits", {**day_q(p), "doctor_user_id": p["user_id"]}).to_list(500)
    mine_today = [v for v in mine if v.get("date") == _today(p)]
    busy = await db.clinic_requests.count_documents({"clinic_id": p["clinic_id"], "visit_id": {"$in": [v["id"] for v in mine]},
                                                    "status": {"$in": ["recue", "en_cours", "a_valider", "partielle"]}})
    day = await _day_appts(p)
    waiting = sum(x["status"] in ("arrive", "prepare") for x in items)
    linked = {a["visit_id"] for a in day}
    nursing = bool(p["modules"].get("nursing"))
    walkins = [{"id": x["id"], "patient_id": x["patient_id"], "patient_name": title_name(x.get("patient_name")), "state": _appt_state(x, nursing), "visit_id": x["id"], "visit_status": x["status"],
                "ds_code": x.get("ds_code"), "motif": x.get("motif") or "", "time": x.get("time"), "sent_to_nurse_at": x.get("sent_to_nurse_at"),
                "arrived_at": x.get("arrived_at"), "kind": x.get("kind"), "direct_to_doctor": bool(x.get("direct_to_doctor")), "yesterday": (x.get("date") or "") < _today(p)}
               for x in mine if x["id"] not in linked and x["status"] != "a_venir" and x.get("kind") != "labo_externe"]
    reqs = await db.clinic_requests.find({"clinic_id": p["clinic_id"], "visit_id": {"$in": [v["id"] for v in mine]}, "status": {"$ne": "annulee"}},
                                         {"_id": 0, "visit_id": 1, "service": 1, "status": 1}).to_list(2000)
    summ = _services_summary(reqs)
    for a in day + walkins:
        s = summ.get(a.get("visit_id"))
        if s and a["state"] in ("services", "retour"):
            a["services"], a["partial_ready"] = s
    partial = [a for a in day + walkins if a.get("partial_ready") and a["state"] == "services"]
    return {"waiting": waiting, "seen": sum(v["status"] in ("termine", "parti", "parti_avant_la_fin") for v in mine_today),
            "results": sum(x["status"] == "retour_medecin" and not x["other_doctor"] for x in items) + len(partial), "in_progress": busy,
            "acts": sum(any(h.get("status") == "en_consultation" for h in v.get("history", [])) for v in mine_today),
            "date": _today(p), "appts": day, "walkins": walkins, "nurse": sum(a["state"] == "infirmier" for a in day), "desk": sum(a["state"] == "accueil" for a in day),
            "confirmed": sum(a["state"] == "confirme" for a in day)}


def _appt_state(v: dict | None, nursing: bool) -> str:
    s = (v or {}).get("status", "a_venir")
    if s == "a_venir":
        return "confirme"
    if s == "arrive":
        return ("infirmier" if v.get("sent_to_nurse_at") else "accueil") if nursing else "pret"
    if s == "prepare":
        return "pret"
    if s == "retour_medecin":
        return "retour"
    if s == "services_en_cours":
        return "services"
    return "termine" if s in ("termine", "parti", "parti_avant_la_fin") else "consult"


async def _day_appts(p: dict) -> list[dict]:
    """Rendez-vous du jour du médecin ; l'état vient de la visite clinique (accueil → infirmier → médecin)."""
    from routers.clinic_visits import _sync_appointments, _today
    day = _today(p)
    await _sync_appointments(p, day)
    prof = await db.doctors.find_one({"user_id": p["user_id"]}, {"_id": 0, "id": 1})
    q = [{"doctor_user_id": p["user_id"], "clinic_id": p["clinic_id"]}] + ([{"doctor_id": prof["id"]}] if prof else [])
    appts = await db.appointments.find({"$or": q, "date": day, "status": {"$nin": ["CANCELLED", "RESCHEDULED", "NO_SHOW"]}},
                                       {"_id": 0, "id": 1, "patient_id": 1, "patient_name": 1, "start_time": 1, "booked_by": 1, "reason": 1, "type": 1}).sort("start_time", 1).to_list(200)
    visits = await p["repo"].find("clinic_visits", {"date": day, "patient_id": {"$in": [a["patient_id"] for a in appts]}}).to_list(500)
    by_appt = {v["appointment_id"]: v for v in visits if v.get("appointment_id")}
    by_pat = {}
    for v in sorted(visits, key=lambda v: v.get("created_at") or ""):
        if v.get("active") or v["patient_id"] not in by_pat:
            by_pat[v["patient_id"]] = v
    nursing = bool(p["modules"].get("nursing"))
    owner: dict[str, dict] = {}
    for a in appts:
        v = by_appt.get(a["id"])
        if v and (a["patient_id"] not in owner or not by_appt.get(owner[a["patient_id"]]["id"])):
            owner[a["patient_id"]] = a
        owner.setdefault(a["patient_id"], a)
    out = []
    for a in appts:
        v = by_appt.get(a["id"]) or by_pat.get(a["patient_id"])
        first = owner[a["patient_id"]]
        grouped = first["id"] != a["id"]
        by = "medecin" if a.get("booked_by") == "doctor" else "medecin_suivi" if a.get("booked_by") == "clinic" else "secretariat"
        out.append({"id": a["id"], "patient_id": a["patient_id"], "time": a["start_time"], "patient_name": title_name((v or {}).get("patient_name") or a.get("patient_name")),
                    "ds_code": (v or {}).get("ds_code"), "by": by, "state": "regroupe" if grouped else _appt_state(v, nursing),
                    "grouped_with": first["start_time"] if grouped else None, "visit_id": (v or {}).get("id"), "visit_status": (v or {}).get("status"),
                    "arrived_at": (v or {}).get("arrived_at"), "sent_to_nurse_at": (v or {}).get("sent_to_nurse_at"), "direct": bool((v or {}).get("direct_to_doctor")),
                    "motif": (v or {}).get("motif") or (a.get("reason") if a.get("reason") != "Sans rendez-vous" else "") or "", "kind": (v or {}).get("kind")})
    return out


@router.get("/doctor/requests")
async def doctor_requests(offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), service: str | None = Query(None, pattern="^(labo|soins|pharmacie)$"),
                          open_only: bool = Query(False), p: dict = Depends(clinic_access("service_requests", "w"))):
    """Suivi des demandes du médecin : celles du jour et celles encore ouvertes, filtrables par service et état."""
    from routers.clinic_visits import _today
    pending = {"status": {"$in": ["recue", "en_cours", "a_valider", "partielle"]}}
    q = {"doctor_user_id": p["user_id"], **(pending if open_only else {"$or": [{"created_at": {"$gte": _today(p)}}, pending]}), **({"service": service} if service else {})}
    rows = await p["repo"].find("clinic_requests", q).sort("created_at", -1).to_list(500)
    return {"items": [_req_out(r) for r in rows[offset:offset + limit]], "total": len(rows)}


@router.post("/visits/{vid}/start")
async def start(vid: str, p: dict = Depends(clinic_access("service_requests", "w"))):
    v = await _visit(p, vid)
    if v["status"] == "a_venir" or (v["status"] == "arrive" and p["modules"].get("nursing")):
        raise HTTPException(403, "Le patient doit d'abord passer par l'accueil et l'infirmier.")
    if v.get("doctor_user_id") not in (None, p["user_id"]):
        if v["status"] != "retour_medecin":
            raise HTTPException(403, "Cette visite est attribuée à un autre médecin.")
        await p["repo"].update("clinic_visits", {"id": vid}, {"$set": {"doctor_user_id": p["user_id"], "doctor_name": p["user"].get("name"),
                                                                     "previous_doctor_name": v.get("doctor_name")}})
        await audit(p["clinic_id"], p["user"], p["roles"], "Visite reprise par un autre médecin", f"n° {v.get('tracking_number')} · précédent : {v.get('doctor_name')}")
    elif not v.get("doctor_user_id"):
        await p["repo"].update("clinic_visits", {"id": vid}, {"$set": {"doctor_user_id": p["user_id"], "doctor_name": p["user"].get("name")}})
    return await change_status(vid, StatusIn(status="en_consultation"), p)


@router.get("/visits/{vid}/consult")
async def consult(vid: str, p: dict = Depends(clinic_access("medical_record", "r"))):
    v = await _visit(p, vid)
    u = await db.users.find_one({"_id": ObjectId(v["patient_id"])}, {"name": 1, "birth_date": 1, "sex": 1, "ds_code": 1, "insurance": 1}) or {}
    allergies, none = await _allergies(v["patient_id"])
    antecedents, access = None, "limited"
    if p["user"].get("role") == "doctor":
        try:
            from routers.records import get_record
            rec = await get_record(v["patient_id"], p["user"])
            antecedents, access = rec.get("antecedents") or "", "full"
        except HTTPException:
            pass
    await audit(p["clinic_id"], p["user"], p["roles"], "Ouverture du dossier médical", f"n° {v.get('tracking_number')}")
    last = await db.clinic_visits.find_one({"clinic_id": p["clinic_id"], "patient_id": v["patient_id"], "id": {"$ne": vid}}, {"date": 1}, sort=[("date", -1)])
    vitals = await db.clinic_vitals.find_one({"clinic_id": p["clinic_id"], "visit_id": vid}, {"_id": 0}, sort=[("at", -1)])
    data = await db.clinic_consults.find_one({"clinic_id": p["clinic_id"], "visit_id": vid}) or {}
    reqs = await db.clinic_requests.find({"clinic_id": p["clinic_id"], "visit_id": vid}, {"status": 1}).to_list(50)
    from routers.clinic_services import vital_thresholds
    recent: dict[str, dict] = {}
    since = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    async for r in db.clinic_requests.find({"clinic_id": p["clinic_id"], "patient_id": v["patient_id"], "service": "labo", "status": "prete",
                                           "visit_id": {"$ne": vid}, "created_at": {"$gte": since}}, {"results": 1, "created_at": 1}).sort("created_at", -1):
        for x in decrypt_json(r.get("results")) or []:
            recent.setdefault(norm(x["analyte"]), {"analyte": x["analyte"], "value": x.get("value"), "unit": x.get("unit", ""), "date": r["created_at"][:10]})
    age = None
    if u.get("birth_date"):
        b = u["birth_date"][:10]
        t = datetime.now().strftime("%Y-%m-%d")
        age = int(t[:4]) - int(b[:4]) - (t[5:] < b[5:])
    return {"visit": _out(v, p), "patient": {"name": title_name(u.get("name")), "age": age, "sex": u.get("sex"), "ds_code": u.get("ds_code"),
                                            "insured": bool(u.get("insurance")) or _out(v, p).get("insured", False)},
            "access": access, "antecedents": antecedents, "allergies": allergies, "no_known_allergy": none,
            "last_visit": (last or {}).get("date"),
            "vitals": vitals and {"values": decrypt_json(vitals["values"]), "by_name": vitals["by_name"], "role": vitals["role"], "at": vitals["at"],
                                   "changes": decrypt_json(vitals.get("changes")) or []},
            "consult": {**(decrypt_json(data.get("data")) or {}), "version": data.get("version") or 1}, "draft": decrypt_json(data.get("order_draft")),
            "counters": {"in_progress": sum(r["status"] in ("recue", "en_cours", "a_valider", "partielle") for r in reqs),
                         "ready": sum(r["status"] == "prete" for r in reqs)},
            "modules": {k: p["modules"].get(k) for k in ("lab", "nursing", "pharmacy")},
            "vital_thresholds": vital_thresholds(p["clinic"]), "recent_labs": recent,
            "clinic_name": p["clinic"]["name"],
            "clinic_address": ", ".join(x for x in (p["clinic"].get("address"), p["clinic"].get("city"), p["clinic"].get("country")) if x)}


class ConsultIn(BaseModel):
    motif_exam: str = Field(default="", max_length=8000)
    diagnosis: str = Field(default="", max_length=4000)
    control: str = Field(default="", max_length=1000)
    report: str = Field(default="", max_length=12000)


@router.put("/visits/{vid}/consult")
async def save_consult(vid: str, body: ConsultIn, p: dict = Depends(clinic_access("medical_record", "w"))):
    v = await _visit(p, vid)
    q = {"clinic_id": p["clinic_id"], "visit_id": vid}
    if v.get("status") in ("termine", "parti", "parti_avant_la_fin"):
        # Consultation terminée : on garde l'ancienne version, la nouvelle s'ajoute.
        prev = await db.clinic_consults.find_one(q, {"data": 1, "version": 1, "updated_at": 1, "by": 1})
        if prev and prev.get("data"):
            await db.clinic_consults.update_one(q, {"$push": {"versions": {"data": prev["data"], "version": prev.get("version") or 1, "at": prev.get("updated_at"), "by": prev.get("by")}},
                                                    "$set": {"version": (prev.get("version") or 1) + 1}})
    await db.clinic_consults.update_one(q, {"$set": {"data": encrypt_json(body.model_dump()), "updated_at": _now(), "by": p["user_id"]}}, upsert=True)
    await audit(p["clinic_id"], p["user"], p["roles"], "Consultation enregistrée", "")
    return {"saved_at": _now()}


class VitalsIn(BaseModel):
    values: dict[str, str]


@router.post("/visits/{vid}/vitals")
async def vitals(vid: str, body: VitalsIn, p: dict = Depends(clinic_access("service_requests", "w"))):
    v = await _visit(p, vid)
    prev = await db.clinic_vitals.find_one({"clinic_id": p["clinic_id"], "visit_id": vid}, {"values": 1}, sort=[("at", -1)])
    old = decrypt_json(prev["values"]) if prev else {}
    new = {k: v2[:20] for k, v2 in body.values.items()}
    changes = [{"key": k, "old": old.get(k) or "", "new": val} for k, val in new.items() if prev and (old.get(k) or "") != val]
    await p["repo"].insert("clinic_vitals", {"visit_id": vid, "values": encrypt_json({**old, **new}), "changes": encrypt_json(changes), **_who(p)})
    if changes:
        await audit(p["clinic_id"], p["user"], p["roles"], "Constante corrigée", f"{v.get('patient_name')} · n° {v.get('tracking_number')} · " + ", ".join(f"{c['key']} {c['old'] or 'vide'} → {c['new']}" for c in changes))
    else:
        await audit(p["clinic_id"], p["user"], p["roles"], "Constantes saisies", f"{v.get('patient_name')} · n° {v.get('tracking_number')}")
    return {"ok": True, "changes": changes}


@router.post("/visits/{vid}/back-to-nurse")
async def back_to_nurse(vid: str, p: dict = Depends(clinic_access("service_requests", "w"))):
    """Constantes non prises : le patient retourne chez l'infirmier, qui est notifié."""
    v = await _visit(p, vid)
    if v["status"] not in ("prepare", "en_consultation", "arrive"):
        raise HTTPException(409, "Ce patient ne peut plus être renvoyé à l'infirmier.")
    at = _now()
    await p["repo"].update("clinic_visits", {"id": vid}, {"$set": {"status": "arrive", "sent_to_nurse_at": at},
                                                         "$push": {"history": {"status": "arrive", "at": at, "by": p["user"].get("name"), "note": "Renvoyé à l'infirmier par le médecin"}}})
    async for m in db.clinic_members.find({"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": "infirmier"}, {"user_id": 1}):
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": m["user_id"], "title": "DocSoins Clinique", "read": False, "created_at": at,
                                           "body": f"Patient n° {v.get('tracking_number')} à préparer (renvoyé par le médecin)"})
    await audit(p["clinic_id"], p["user"], p["roles"], "Renvoyé à l'infirmier", f"{v.get('patient_name')} · n° {v.get('tracking_number')}")
    return {"ok": True}


class FinishIn(BaseModel):
    action: str = Field(pattern="^(wait|finish|next)$")


@router.post("/visits/{vid}/finish")
async def finish(vid: str, body: FinishIn, p: dict = Depends(clinic_access("service_requests", "w"))):
    target = "services_en_cours" if body.action == "wait" else "termine"
    out = await change_status(vid, StatusIn(status=target), p)
    nxt = None
    if body.action == "next":
        items = (await queue(p))["items"]
        nxt = next((x["id"] for x in items if x["id"] != vid and not x["other_doctor"] and x["status"] in ("arrive", "prepare", "retour_medecin")), None)
    return {"visit": out, "next_visit_id": nxt}


# ---------- Catalogues ----------

CATALOG_RES = {"lab": "lab_requests", "panel": "lab_requests", "care": "service_requests", "drug": "prescription"}


@router.get("/catalog/{kind}")
async def catalog(kind: str, q: str = Query("", max_length=60), p: dict = Depends(clinic_access("service_requests", "r"))):
    if kind not in CATALOG_RES:
        raise HTTPException(404, "Catalogue inconnu.")
    msg = denial(p["roles"], p["modules"], CATALOG_RES[kind], "w") if kind != "care" else None
    if msg and kind in ("lab", "panel") and not p["modules"].get("lab"):
        msg = None  # module coupé : analyses imprimées pour un labo extérieur
    if msg:
        raise HTTPException(403, msg)
    await ensure_catalogs(p["clinic_id"])
    items = await db.clinic_catalog.find({"clinic_id": p["clinic_id"], "kind": kind, "active": True}, {"_id": 0, "clinic_id": 0}).to_list(500)
    if kind == "panel":
        return {"items": items}
    if not norm(q):
        return {"items": [i for i in items if i.get("frequent")] if kind == "lab" else items[:12]}
    return {"items": search(items, q)}


# ---------- Envoi aux services ----------

class Line(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    tube: str | None = None
    tube_label: str | None = None
    product: str | None = None
    dose: str | None = None
    route: str | None = None
    duration: str | None = None
    times: list[str] | None = None
    instructions: str | None = None
    form: str | None = None
    posology: str | None = None
    quantity: str | None = None
    penicillin: bool = False
    off_list: bool = False
    intakes: dict[str, float] | None = None


class Part(BaseModel):
    items: list[Line] = Field(default_factory=list)
    priority: str = Field(default="normale", pattern="^(normale|urgente)$")
    note: str = Field(default="", max_length=500)
    dispense_internal: bool = True
    renewals: int = Field(default=0, ge=0, le=12)
    clinical_info: str = Field(default="", max_length=500)


class OrdersIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=80)
    lab: Part = Field(default_factory=Part)
    care: Part = Field(default_factory=Part)
    rx: Part = Field(default_factory=Part)
    draft: bool = False
    allergy_override: str | None = None


def _conflicts(drugs: list[Line], allergies: list[str]) -> list[str]:
    a = " ".join(norm(x) for x in allergies)
    out = []
    for d in drugs:
        n = norm(d.name)
        if (d.penicillin and ("penicil" in a or "amoxi" in a or "beta-lact" in a)) or any(w and w in n for w in a.split() if len(w) > 4):
            out.append(d.name)
    return out


@router.post("/visits/{vid}/orders")
async def send_orders(vid: str, body: OrdersIn, p: dict = Depends(clinic_access("service_requests", "w"))):
    v = await _visit(p, vid)
    if body.draft:
        await db.clinic_consults.update_one({"clinic_id": p["clinic_id"], "visit_id": vid},
                                            {"$set": {"order_draft": encrypt_json(body.model_dump(exclude={"idempotency_key", "draft"})), "updated_at": _now()}}, upsert=True)
        return {"draft": True, "saved_at": _now()}
    prev = await p["repo"].find_one("clinic_dispatches", {"idem_key": body.idempotency_key})
    if prev:
        return prev["result"]
    if v["status"] in ("termine", "parti", "parti_avant_la_fin"):
        raise HTTPException(409, "La visite est terminée : rien ne peut plus être envoyé.")
    allergies, _ = await _allergies(v["patient_id"])
    bad = _conflicts(body.rx.items, allergies)
    if bad and not body.allergy_override:
        raise HTTPException(409, {"code": "ALLERGY", "drugs": bad, "allergies": allergies,
                                  "message": f"Envoi bloqué : {', '.join(bad)} est incompatible avec l'allergie connue ({', '.join(allergies)})."})
    if bad and body.allergy_override not in ALLERGY_REASONS:
        raise HTTPException(400, "Choisissez le motif de la confirmation.")
    did = str(uuid.uuid4())
    try:
        await p["repo"].insert("clinic_dispatches", {"id": did, "idem_key": body.idempotency_key, "visit_id": vid, "status": "pending", "at": _now()})
    except DuplicateKeyError:
        prev = await p["repo"].find_one("clinic_dispatches", {"idem_key": body.idempotency_key})
        return prev.get("result") or {"pending": True}
    if bad:
        await audit(p["clinic_id"], p["user"], p["roles"], "Alerte allergie confirmée", f"n° {v.get('tracking_number')} · motif : {body.allergy_override}")
    parts = {"labo": (body.lab, "lab"), "soins": (body.care, "nursing"), "pharmacie": (body.rx, "pharmacy")}
    sent, printed, rx_doc = [], {}, None
    if body.rx.items:
        from routers.prescriptions import create_clinic_prescription
        vit = await db.clinic_vitals.find_one({"clinic_id": p["clinic_id"], "visit_id": vid}, sort=[("at", -1)])
        weight = (decrypt_json(vit["values"]) or {}).get("poids") if vit else None
        rx_doc = await create_clinic_prescription(p, v, [i.model_dump() for i in body.rx.items], body.rx.renewals, weight)
        await audit(p["clinic_id"], p["user"], p["roles"], "Ordonnance signée", f"{rx_doc['code']} · n° {v.get('tracking_number')}")
    for service, (part, module) in parts.items():
        if not part.items:
            continue
        internal = p["modules"].get(module) and (service != "pharmacie" or part.dispense_internal)
        if not internal:
            if service != "soins":
                printed[service] = [i.model_dump() for i in part.items]
            continue
        rid = str(uuid.uuid4())
        extra = {"prescription_id": rx_doc["id"], "prescription_code": rx_doc["code"]} if service == "pharmacie" and rx_doc else {}
        if service == "labo":
            extra["clinical_info"] = encrypt_json(part.clinical_info)
            extra["exam_number"] = await exam_number(p)
            cat = {i["name"]: i for i in await db.clinic_catalog.find({"clinic_id": p["clinic_id"], "kind": "lab"}, {"_id": 0, "name": 1, "tube": 1, "tube_label": 1}).to_list(500)}
            for i in part.items:
                if i.name in cat and not i.tube_label:
                    i.tube, i.tube_label = cat[i.name].get("tube"), cat[i.name].get("tube_label")
        await p["repo"].insert("clinic_requests", {**extra,
            "id": rid, "visit_id": vid, "tracking_number": v.get("tracking_number"), "patient_id": v["patient_id"], "patient_name": v.get("patient_name"),
            "doctor_user_id": p["user_id"], "service": service, "lines": encrypt_json([{**i.model_dump(), "id": i.id or str(uuid.uuid4())} for i in part.items]),
            "priority": part.priority, "note": encrypt_json(part.note), "status": "recue", "version": 1, "versions": [],
            "history": [{"status": "recue", **_who(p)}], "comments": [], "dispatch_id": did, "by_name": p["user"].get("name"), "created_at": _now()})
        sent.append({"service": service, "request_id": rid, "count": len(part.items)})
        await _notify_service(p, service, v, part.priority == "urgente")
        await audit(p["clinic_id"], p["user"], p["roles"], "Demande envoyée", f"{SERVICES[service][2]} · n° {v.get('tracking_number')} · {len(part.items)} ligne(s)")
    result = {"dispatch_id": did, "sent": sent, "printed": printed, "at": _now(), "prescription": rx_doc}
    await db.clinic_dispatches.update_one({"id": did}, {"$set": {"status": "done", "result": result}})
    await db.clinic_consults.update_one({"clinic_id": p["clinic_id"], "visit_id": vid}, {"$unset": {"order_draft": ""}})
    if sent and any(s["service"] in ("labo", "soins") for s in sent):
        cur = await _visit(p, vid)
        if cur["status"] == "en_consultation":
            from routers.clinic_visits import change_status, StatusIn
            try:
                await change_status(vid, StatusIn(status="services_en_cours"), p)
            except HTTPException:
                pass
    return result


async def _notify_service(p: dict, service: str, v: dict, urgent: bool = False) -> None:
    """Notification dans l'application, sans aucune donnée médicale."""
    role = {"labo": "laboratoire", "soins": "infirmier", "pharmacie": "pharmacie"}[service]
    async for m in db.clinic_members.find({"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": role}, {"user_id": 1}):
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": m["user_id"], "title": "Demande urgente" if urgent else "Nouvelle demande",
                                           "body": f"Nouvelle demande pour le patient {v.get('tracking_number')}", "read": False, "created_at": _now()})


# ---------- Côté services et suivi du médecin ----------

def _service_for(p: dict, service: str, action: str = "r") -> None:
    if service not in SERVICES:
        raise HTTPException(404, "Service inconnu.")
    msg = denial(p["roles"], p["modules"], SERVICES[service][0], action)
    if msg:
        raise HTTPException(403, msg)


@router.get("/visits/{vid}/requests")
async def visit_requests(vid: str, p: dict = Depends(clinic_access("service_requests", "r"))):
    await _visit(p, vid)
    rows = await p["repo"].find("clinic_requests", {"visit_id": vid}).sort("created_at", 1).to_list(100)
    return {"items": [_req_out(r) for r in rows]}


@router.get("/requests")
async def service_requests(service: str, p: dict = Depends(clinic_access())):
    _service_for(p, service)
    from routers.clinic_visits import _today
    rows = await p["repo"].find("clinic_requests", {"service": service, "created_at": {"$gte": _today(p)}}).sort("created_at", -1).to_list(300)
    return {"items": [_req_out(r) for r in rows], "labels": REQUEST_LABELS}


async def _request(p: dict, rid: str) -> dict:
    r = await p["repo"].find_one("clinic_requests", {"id": rid})
    if not r:
        raise HTTPException(404, "Demande introuvable.")
    return r


class ReqStatusIn(BaseModel):
    status: str


@router.post("/requests/{rid}/status")
async def request_status(rid: str, body: ReqStatusIn, p: dict = Depends(clinic_access())):
    r = await _request(p, rid)
    _service_for(p, r["service"], "w")
    if body.status == r["status"]:
        return _req_out(r)
    if body.status not in REQUEST_TRANSITIONS.get(r["status"], set()):
        raise HTTPException(409, f"Passage impossible : « {REQUEST_LABELS[r['status']]} » vers « {REQUEST_LABELS.get(body.status, body.status)} ».")
    new = await p["repo"].update("clinic_requests", {"id": rid, "status": r["status"]},
                                 {"$set": {"status": body.status}, "$push": {"history": {"status": body.status, **_who(p)}}})
    if not new:
        raise HTTPException(409, "La demande vient d'être modifiée : rechargez.")
    await audit(p["clinic_id"], p["user"], p["roles"], "Statut de demande modifié", f"{SERVICES[r['service']][2]} · n° {r.get('tracking_number')} · {REQUEST_LABELS[body.status]}")
    return _req_out(new)


@router.post("/requests/{rid}/cancel")
async def cancel_request(rid: str, p: dict = Depends(clinic_access("service_requests", "w"))):
    r = await _request(p, rid)
    if r["status"] != "recue":
        raise HTTPException(409, f"Impossible d'annuler : la demande est « {REQUEST_LABELS[r['status']]} ». Seule une demande reçue, pas encore commencée, peut être annulée.")
    new = await p["repo"].update("clinic_requests", {"id": rid, "status": "recue"},
                                 {"$set": {"status": "annulee"}, "$push": {"history": {"status": "annulee", **_who(p)}}})
    if not new:
        raise HTTPException(409, "Impossible d'annuler : le service vient de commencer.")
    await audit(p["clinic_id"], p["user"], p["roles"], "Demande annulée", f"{SERVICES[r['service']][2]} · n° {r.get('tracking_number')}")
    return _req_out(new)


class LinesIn(BaseModel):
    items: list[Line]


@router.put("/requests/{rid}/lines")
async def edit_lines(rid: str, body: LinesIn, p: dict = Depends(clinic_access("service_requests", "w"))):
    """Modification : nouvelle version, l'ancienne est conservée."""
    r = await _request(p, rid)
    if r["status"] in ("annulee", "faite", "delivree"):
        raise HTTPException(409, "Demande clôturée : elle ne peut plus être modifiée.")
    new = await p["repo"].update("clinic_requests", {"id": rid, "version": r["version"]},
                                 {"$set": {"lines": encrypt_json([{**i.model_dump(), "id": i.id or str(uuid.uuid4())} for i in body.items]), "version": r["version"] + 1},
                                  "$push": {"versions": {"version": r["version"], "lines": r["lines"], **_who(p)}}})
    if not new:
        raise HTTPException(409, "La demande vient d'être modifiée : rechargez.")
    await audit(p["clinic_id"], p["user"], p["roles"], "Demande modifiée", f"version {new['version']}")
    return _req_out(new)


class CommentIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    line_id: str | None = None


@router.post("/requests/{rid}/comments")
async def comment(rid: str, body: CommentIn, p: dict = Depends(clinic_access())):
    r = await _request(p, rid)
    from_service = can(p["roles"], p["modules"], SERVICES[r["service"]][0], "r") and r["doctor_user_id"] != p["user_id"]
    if not from_service and not can(p["roles"], p["modules"], "threads", "w"):
        raise HTTPException(403, "Accès refusé : votre rôle ne permet pas d'écrire sur cette demande.")
    c = {"id": str(uuid.uuid4()), "line_id": body.line_id, "text": encrypt_json(body.text.strip()), "from_service": from_service, **_who(p)}
    unread = {"unread_doctor": True} if from_service else {"unread_service": True}
    new = await p["repo"].update("clinic_requests", {"id": rid}, {"$push": {"comments": c}, "$set": {**unread, "last_comment_at": c["at"]}})
    if from_service:
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": r["doctor_user_id"], "title": "Nouveau commentaire",
                                           "body": f"Nouveau commentaire pour le patient {r.get('tracking_number')}", "read": False, "created_at": _now()})
    await audit(p["clinic_id"], p["user"], p["roles"], "Commentaire sur une demande", f"n° {r.get('tracking_number')}")
    return _req_out(new)


@router.get("/threads")
async def threads(p: dict = Depends(clinic_access("threads", "r"))):
    rows = await p["repo"].find("clinic_requests", {"doctor_user_id": p["user_id"], "comments.0": {"$exists": True}}).to_list(300)
    rows.sort(key=lambda r: (0 if r.get("unread_doctor") else 1, -(datetime.fromisoformat(r["last_comment_at"]).timestamp() if r.get("last_comment_at") else 0)))
    return {"items": [{**_req_out(r), "unread": bool(r.get("unread_doctor"))} for r in rows],
            "unread": sum(bool(r.get("unread_doctor")) for r in rows)}


@router.post("/threads/{rid}/read")
async def thread_read(rid: str, p: dict = Depends(clinic_access("threads", "r"))):
    await p["repo"].update("clinic_requests", {"id": rid, "doctor_user_id": p["user_id"]}, {"$set": {"unread_doctor": False}})
    return {"ok": True}
