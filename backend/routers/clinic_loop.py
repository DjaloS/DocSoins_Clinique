"""DocSoins Clinique (étape C) : équivalents, retour des résultats, contrôle, compte rendu, départ, facturation, tableaux de bord."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from clinic_permissions import CLOSED_STATUSES, REQUEST_LABELS, VISIT_LABELS
from database import db
from routers.clinic_consult import _now, _req_out, _request, _visit, _who
from routers.clinic_mode import audit, clinic_access
from routers.clinic_visits import StatusIn, _local, _today, _yday, change_status, day_q
from routers.clinic_services import photos_out
from security import decrypt_json, encrypt_json
import report_ai

router = APIRouter(prefix="/api/clinic", tags=["clinic-loop"])
SERVICE_LABEL = {"labo": "Laboratoire", "soins": "Soins infirmiers", "pharmacie": "Pharmacie"}
ROLE_OF = {"labo": "laboratoire", "soins": "infirmier", "pharmacie": "pharmacie"}


def _dmy(day: str) -> str:
    return "/".join(reversed(day.split("-")))


async def _members(p: dict, roles: list[str]) -> list[str]:
    return await db.clinic_members.distinct("user_id", {"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": {"$in": roles}})


async def _notify(user_ids: list[str], body: str) -> None:
    for uid in {u for u in user_ids if u}:
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "title": "DocSoins Clinique", "body": body, "read": False, "created_at": _now()})


async def _alert(p: dict, doctor_uid: str | None, visit_id: str, text: str, kind: str = "info") -> None:
    if not doctor_uid:
        return
    await db.clinic_alerts.insert_one({"id": str(uuid.uuid4()), "clinic_id": p["clinic_id"], "doctor_user_id": doctor_uid, "visit_id": visit_id,
                                       "text": text, "kind": kind, "read": False, "at": _now()})
    await _notify([doctor_uid], text)


# ---------- Équivalent proposé par la pharmacie ----------

class ProposeIn(BaseModel):
    product: str = Field(min_length=2, max_length=200)
    reason: str = Field(default="", max_length=200)


@router.post("/pharmacy/requests/{rid}/lines/{line_id}/propose")
async def propose(rid: str, line_id: str, body: ProposeIn, p: dict = Depends(clinic_access("dispensing", "w"))):
    from routers.clinic_services import _allergies, _pharma_out
    r = await _request(p, rid)
    li = next((x for x in decrypt_json(r["lines"]) or [] if x["id"] == line_id), None) if r["service"] == "pharmacie" else None
    if not li:
        raise HTTPException(404, "Ligne introuvable.")
    d = (r.get("dispensing") or {}).get(line_id, {})
    if (d.get("proposal") or {}).get("state") == "pending":
        raise HTTPException(409, "Une proposition attend déjà la réponse du médecin.")
    prop = {"id": str(uuid.uuid4()), "product": encrypt_json(body.product.strip()), "reason": encrypt_json(body.reason.strip()), "state": "pending", **_who(p)}
    text = f"Proposition d'équivalent : {body.product.strip()} à la place de {li['name']}" + (f" ({body.reason.strip()})" if body.reason.strip() else "")
    c = {"id": str(uuid.uuid4()), "line_id": line_id, "text": encrypt_json(text), "from_service": True, **_who(p)}
    new = await p["repo"].update("clinic_requests", {"id": rid}, {"$set": {f"dispensing.{line_id}.proposal": prop, "unread_doctor": True, "last_comment_at": c["at"]},
                                                                  "$push": {"comments": c}})
    await _alert(p, r.get("doctor_user_id"), r["visit_id"], f"Proposition d'équivalent de la pharmacie pour le patient {r.get('tracking_number')}", "equivalent")
    await audit(p["clinic_id"], p["user"], p["roles"], "Équivalent proposé", f"n° {r.get('tracking_number')}")
    a, none = await _allergies(r["patient_id"])
    return _pharma_out(new, a, none)


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(accept|keep)$")


@router.post("/requests/{rid}/lines/{line_id}/equivalent")
async def decide(rid: str, line_id: str, body: DecisionIn, p: dict = Depends(clinic_access("service_requests", "w"))):
    r = await _request(p, rid)
    if r["service"] != "pharmacie":
        raise HTTPException(404, "Demande introuvable.")
    if r.get("doctor_user_id") != p["user_id"]:
        raise HTTPException(403, "Seul le médecin prescripteur peut répondre à cette proposition.")
    prop = ((r.get("dispensing") or {}).get(line_id) or {}).get("proposal")
    if not prop or prop["state"] != "pending":
        raise HTTPException(409, "Aucune proposition en attente pour cette ligne.")
    lines = decrypt_json(r["lines"]) or []
    li = next((x for x in lines if x["id"] == line_id), None)
    product = decrypt_json(prop["product"])
    ok = body.decision == "accept"
    key = f"dispensing.{line_id}"
    upd = {f"{key}.proposal.state": "accepted" if ok else "kept", f"{key}.proposal.decided_by_name": p["user"].get("name"),
           f"{key}.proposal.decided_at": _now(), "unread_service": True}
    text = f"Équivalent accepté : {product} à la place de {li['name']}" if ok else f"Garder le produit prescrit : {li['name']}"
    push = {"comments": {"id": str(uuid.uuid4()), "line_id": line_id, "text": encrypt_json(text), "from_service": False, **_who(p)}}
    if ok:
        upd.update({f"{key}.equivalent_approved": True, f"{key}.equivalent": product, "version": r["version"] + 1,
                    "lines": encrypt_json([{**x, "name": product, "equivalent_of": x["name"], "off_list": False} if x["id"] == line_id else x for x in lines])})
        push["versions"] = {"version": r["version"], "lines": r["lines"], **_who(p)}
    new = await p["repo"].update("clinic_requests", {"id": rid, f"{key}.proposal.state": "pending"}, {"$set": upd, "$push": push})
    if not new:
        raise HTTPException(409, "La proposition vient d'être traitée : rechargez.")
    detail = f"n° {r.get('tracking_number')}"
    if ok and r.get("prescription_id"):
        from routers.prescriptions import clinic_rx_new_version
        rx = await clinic_rx_new_version(p, r["prescription_id"], li["name"], product)
        if rx:
            new = await p["repo"].update("clinic_requests", {"id": rid}, {"$set": {"prescription_id": rx["id"], "prescription_code": rx["code"]}})
            detail += f" · ordonnance {rx['code']} version {rx['version']}"
    await audit(p["clinic_id"], p["user"], p["roles"], "Équivalent accepté" if ok else "Équivalent refusé, produit prescrit gardé", detail)
    await _notify(await _members(p, ["pharmacie"]), f"Réponse du médecin pour le patient {r.get('tracking_number')}")
    return _req_out(new)


# ---------- Retour des résultats ----------

async def _open_requests(p: dict, vid: str) -> int:
    return await db.clinic_requests.count_documents({"clinic_id": p["clinic_id"], "visit_id": vid, "status": {"$nin": ["prete", "faite", "delivree", "non_faite", "annulee"]}})


async def back_if_done(p: dict, r: dict) -> None:
    """Soins ou pharmacie terminés : si tous les services ont fini, le patient passe à « Retour médecin »."""
    v = await db.clinic_visits.find_one({"clinic_id": p["clinic_id"], "id": r["visit_id"]}, {"status": 1})
    if not v or v["status"] != "services_en_cours" or await _open_requests(p, r["visit_id"]):
        return
    try:
        await change_status(r["visit_id"], StatusIn(status="retour_medecin"), p)
    except HTTPException:
        return
    await _alert(p, r.get("doctor_user_id"), r["visit_id"], f"Tous les services ont terminé pour le patient {r.get('tracking_number')}", "results")

async def results_ready(p: dict, r: dict, corrected: bool) -> None:
    """Appelé après validation d'un résultat : tous les résultats attendus rendus = retour médecin + alerte."""
    if r.get("external"):
        return
    pending = await db.clinic_requests.count_documents({"clinic_id": p["clinic_id"], "visit_id": r["visit_id"], "service": "labo",
                                                        "status": {"$nin": ["prete", "non_faite", "annulee"]}})
    if pending:
        return
    f = await db.clinic_followups.find_one_and_update({"clinic_id": p["clinic_id"], "visit_id": r["visit_id"], "kind": "resultat_attendu", "result_ready": False},
                                                      {"$set": {"result_ready": True, "ready_at": _now()}})
    if f:
        if not corrected:
            await _alert(p, f.get("doctor_user_id"), r["visit_id"], f"Résultat prêt pour le patient {r.get('tracking_number')} (parti, suivi des demandes)", "results")
        return
    v = await db.clinic_visits.find_one({"clinic_id": p["clinic_id"], "id": r["visit_id"]}, {"status": 1})
    if v and v["status"] == "services_en_cours" and not await _open_requests(p, r["visit_id"]):
        try:
            await change_status(r["visit_id"], StatusIn(status="retour_medecin"), p)
        except HTTPException:
            pass
    if not corrected:
        await _alert(p, r.get("doctor_user_id"), r["visit_id"], f"Résultats prêts pour le patient {r.get('tracking_number')}", "results")


async def track_pending(p: dict, v: dict) -> None:
    """Départ normal avec un résultat encore attendu : il reste suivi (médecin, accueil, administratrice)."""
    rows = await p["repo"].find("clinic_requests", {"visit_id": v["id"], "service": "labo", "status": {"$nin": ["prete", "non_faite", "annulee"]}}, {"id": 1}).to_list(50)
    if not rows:
        return
    tn = v.get("tracking_number")
    await db.clinic_followups.update_one({"clinic_id": p["clinic_id"], "visit_id": v["id"], "kind": "resultat_attendu"}, {"$setOnInsert": {
        "id": str(uuid.uuid4()), "tracking_number": tn, "patient_name": v.get("patient_name"), "phone": v.get("phone"), "doctor_user_id": v.get("doctor_user_id"),
        "request_ids": [x["id"] for x in rows], "items": [], "state": "a_suivre", "result_ready": False, "left_at": _now(), **_who(p)}}, upsert=True)
    await _alert(p, v.get("doctor_user_id"), v["id"], f"Patient {tn} parti : résultat attendu, voir le suivi des demandes")
    await audit(p["clinic_id"], p["user"], p["roles"], "Résultat attendu après départ", f"n° {tn} · {len(rows)} analyse(s)")


@router.get("/doctor/pending-results")
async def pending_results(p: dict = Depends(clinic_access("service_requests", "w"))):
    fs = await p["repo"].find("clinic_followups", {"kind": "resultat_attendu", "doctor_user_id": p["user_id"], "doctor_done": {"$ne": True}},
                              {"_id": 0, "clinic_id": 0, "phone": 0}).sort("left_at", -1).to_list(200)
    reqs = await p["repo"].find("clinic_requests", {"id": {"$in": [i for f in fs for i in f["request_ids"]]}}, {"id": 1, "lines": 1, "status": 1}).to_list(500)
    by = {r["id"]: {"lines": [x["name"] for x in decrypt_json(r["lines"]) or []], "status_label": REQUEST_LABELS[r["status"]]} for r in reqs}
    return {"items": [{**f, "requests": [by[i] for i in f.pop("request_ids") if i in by]} for f in fs]}


@router.post("/doctor/pending-results/{fid}/seen")
async def pending_seen(fid: str, p: dict = Depends(clinic_access("service_requests", "w"))):
    await p["repo"].update("clinic_followups", {"id": fid, "doctor_user_id": p["user_id"]}, {"$set": {"doctor_done": True, "doctor_done_at": _now()}})
    return {"ok": True}


@router.get("/visits/{vid}/results")
async def visit_results(vid: str, p: dict = Depends(clinic_access("lab_results", "r"))):
    v = await _visit(p, vid)
    rows = await p["repo"].find("clinic_requests", {"visit_id": vid, "service": "labo", "status": {"$ne": "annulee"}}).sort("created_at", 1).to_list(50)
    items = [{"id": r["id"], "status": r["status"], "status_label": REQUEST_LABELS[r["status"]],
              "lines": [x["name"] for x in decrypt_json(r["lines"]) or []], "photos": photos_out(r) if r["status"] == "prete" else [],
              "versions": [{**{k: x.get(k) for k in ("version", "visa_name", "visa_at", "critical_reason", "corrected")}, "rows": decrypt_json(x["rows"])}
                           for x in r.get("result_versions", [])]} for r in rows]
    await audit(p["clinic_id"], p["user"], p["roles"], "Lecture des résultats", f"n° {v.get('tracking_number')}")
    return {"items": items}


# ---------- Contrôle ----------

class ControlIn(BaseModel):
    days: int | None = Field(default=None, ge=1, le=400)
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")
    doctor_user_id: str | None = None
    motif: str = Field(default="Contrôle", min_length=2, max_length=120)


def _appt_out(a: dict | None) -> dict | None:
    return a and {k: a.get(k) for k in ("id", "date", "start_time", "doctor_name", "doctor_user_id", "reason", "status")}


@router.get("/visits/{vid}/control")
async def get_control(vid: str, p: dict = Depends(clinic_access("medical_record", "r"))):
    await _visit(p, vid)
    a = await db.appointments.find_one({"clinic_id": p["clinic_id"], "clinic_visit_id": vid, "status": {"$ne": "CANCELLED"}}, {"_id": 0})
    docs = await db.clinic_members.find({"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": "medecin"}, {"_id": 0, "user_id": 1, "name": 1}).to_list(100)
    return {"appointment": _appt_out(a), "doctors": docs}


@router.post("/visits/{vid}/control")
async def set_control(vid: str, body: ControlIn, p: dict = Depends(clinic_access("medical_record", "w"))):
    v = await _visit(p, vid)
    if body.date:
        day = body.date
    elif body.days:
        day = (_local(p).date() + timedelta(days=body.days)).isoformat()
    else:
        raise HTTPException(400, "Indiquez un délai en jours ou une date.")
    if day <= _today(p):
        raise HTTPException(400, "Choisissez une date après aujourd'hui.")
    duid = body.doctor_user_id or p["user_id"]
    m = await db.clinic_members.find_one({"clinic_id": p["clinic_id"], "user_id": duid, "status": "ACTIVE", "roles": "medecin"}, {"name": 1})
    if not m:
        raise HTTPException(400, "Choisissez un médecin de la clinique.")
    prof = await db.doctors.find_one({"user_id": duid}, {"_id": 0, "id": 1})
    fields = {"doctor_id": (prof or {}).get("id"), "doctor_user_id": duid, "doctor_name": m["name"], "date": day, "start_time": body.time,
              "reason": body.motif.strip(), "updated_at": _now()}
    prev = await db.appointments.find_one({"clinic_id": p["clinic_id"], "clinic_visit_id": vid, "status": {"$ne": "CANCELLED"}}, {"_id": 0, "id": 1})
    if prev:
        await db.appointments.update_one({"id": prev["id"]}, {"$set": fields})
        aid = prev["id"]
    else:
        aid = str(uuid.uuid4())
        await db.appointments.insert_one({**fields, "id": aid, "patient_id": v["patient_id"], "patient_name": v.get("patient_name"), "patient_phone": v.get("phone"),
                                          "end_time": None, "mode": "IN_PERSON", "status": "CONFIRMED", "type": "FOLLOW_UP", "online_payment_required": False,
                                          "fee_gnf": 0, "payment_status": "PENDING", "invoice_id": None, "booked_by": "clinic", "clinic_id": p["clinic_id"],
                                          "clinic_visit_id": vid, "created_at": _now()})
    await audit(p["clinic_id"], p["user"], p["roles"], "Rendez-vous de contrôle", f"n° {v.get('tracking_number')} · {_dmy(day)}")
    await _notify(await _members(p, ["secretaire"]), f"Rendez-vous de contrôle le {_dmy(day)} pour le patient {v.get('tracking_number')}")
    return {"appointment": _appt_out(await db.appointments.find_one({"id": aid}, {"_id": 0}))}


# ---------- Compte rendu ----------

TITLES = ["Motif", "Examen clinique", "Résultats d'examens", "Diagnostic retenu", "Traitement et soins", "Prochain rendez-vous", "Informations manquantes"]
SYSTEM = report_ai.SYSTEM.replace("Réponds uniquement", "7. Dans « Informations manquantes », liste ce qui manque pour un compte rendu complet, sinon écris « Aucune ».\n"
                                                       "8. Texte en français médical clair.\nRéponds uniquement")
NOT_SIGNED = "Compte rendu non signé : rien n'est imprimé ni remis au patient avant la signature."


def _rep_out(doc: dict | None) -> dict | None:
    if not doc:
        return None
    return {**{k: doc.get(k) for k in ("id", "status", "version", "ai_generated", "created_at", "updated_at", "validated_at", "shared_at")},
            "sections": decrypt_json(doc["enc"]) or [], "signed_versions": [{"version": x["version"], "validated_at": x["validated_at"]} for x in doc.get("versions", [])],
            "signed": bool(doc.get("versions")), "status_label": {"DRAFT": "Brouillon, à signer", "VALIDATED": "Signé", "SENT": "Signé et remis"}[doc["status"]]}


async def _context(p: dict, v: dict) -> tuple[dict, str]:
    c = decrypt_json((await db.clinic_consults.find_one({"clinic_id": p["clinic_id"], "visit_id": v["id"]}) or {}).get("data")) or {}
    vit = await db.clinic_vitals.find_one({"clinic_id": p["clinic_id"], "visit_id": v["id"]}, sort=[("at", -1)])
    reqs = await db.clinic_requests.find({"clinic_id": p["clinic_id"], "visit_id": v["id"], "status": {"$ne": "annulee"}}).to_list(50)
    out = {"Motif de visite": v.get("motif") or "", "Motif et examen (notes du médecin)": c.get("motif_exam") or "", "Diagnostic (notes du médecin)": c.get("diagnosis") or "",
           "Constantes": ", ".join(f"{k} {x}" for k, x in (decrypt_json(vit["values"]) or {}).items()) if vit else ""}
    for r in reqs:
        lines = decrypt_json(r["lines"]) or []
        names = "; ".join(" ".join(str(x) for x in (li.get("name"), li.get("posology"), li.get("dose"), li.get("duration")) if x) for li in lines)
        out[f"Demande {SERVICE_LABEL[r['service']]} ({REQUEST_LABELS[r['status']]})"] = names
        if r.get("result_versions"):
            last = r["result_versions"][-1]
            out[f"Résultats (version {last['version']})"] = "; ".join(f"{x['analyte']} {x['value']} {x.get('unit') or ''}{' (' + x['flag'] + ')' if x.get('flag') else ''}{' CRITIQUE' if x.get('critical') else ''}"
                                                                   for x in decrypt_json(last["rows"]) or [])
    a = await db.appointments.find_one({"clinic_id": p["clinic_id"], "clinic_visit_id": v["id"], "status": {"$ne": "CANCELLED"}}, {"date": 1})
    out["Rendez-vous de contrôle"] = _dmy(a["date"]) if a else (c.get("control") or "")
    u = await db.users.find_one({"_id": ObjectId(v["patient_id"])}, {"name": 1, "phone": 1}) or {}
    text = "\n".join(f"{k} : {x or 'non renseigné'}" for k, x in out.items())
    return out, report_ai.scrub(text, u.get("name") or v.get("patient_name"), u.get("phone"))


def _prefill(data: dict) -> list[dict]:
    res = "\n".join(x for k, x in data.items() if k.startswith("Résultats"))
    rx = "\n".join(x for k, x in data.items() if k.startswith("Demande Pharmacie") or k.startswith("Demande Soins"))
    vals = [data["Motif de visite"], data["Motif et examen (notes du médecin)"], res, data["Diagnostic (notes du médecin)"], rx, data["Rendez-vous de contrôle"], ""]
    return [{"title": t, "content": x or report_ai.TODO} for t, x in zip(TITLES, vals)]


async def _report(p: dict, vid: str) -> dict | None:
    return await db.medical_reports.find_one({"clinic_id": p["clinic_id"], "clinic_visit_id": vid}, {"_id": 0})


@router.get("/visits/{vid}/report")
async def get_report(vid: str, p: dict = Depends(clinic_access("reports", "r"))):
    await _visit(p, vid)
    return {"report": _rep_out(await _report(p, vid))}


class DraftIn(BaseModel):
    use_ai: bool = True


@router.post("/visits/{vid}/report")
async def draft_report(vid: str, body: DraftIn, p: dict = Depends(clinic_access("reports", "w"))):
    v = await _visit(p, vid)
    prev = await _report(p, vid)
    if prev and prev["status"] != "DRAFT":
        return {"report": _rep_out(prev)}
    data, ctx = await _context(p, v)
    if body.use_ai:
        try:
            sections = report_ai.normalize(TITLES, report_ai.parse_json(await report_ai.llm(SYSTEM, f"Document : compte rendu de consultation en clinique.\n"
                                                                                           f"Sections demandées : {TITLES}\n\nDonnées de la visite :\n{ctx}")))
        except Exception:
            raise HTTPException(502, "Assistant de rédaction indisponible. Réessayez ou rédigez vous-même.")
    else:
        sections = _prefill(data)
    if prev:
        await db.medical_reports.update_one({"id": prev["id"]}, {"$set": {"enc": encrypt_json(sections), "version": prev["version"] + 1, "ai_generated": body.use_ai, "updated_at": _now()},
                                                                 "$push": {"edits": {"version": prev["version"], "enc": prev["enc"], **_who(p)}}})
    else:
        await db.medical_reports.update_one({"clinic_id": p["clinic_id"], "clinic_visit_id": vid}, {"$setOnInsert": {
            "id": str(uuid.uuid4()), "patient_id": v["patient_id"], "doctor_user_id": p["user_id"], "doctor_name": p["user"].get("name"), "kind": "compte_rendu",
            "status": "DRAFT", "ai_generated": body.use_ai, "version": 1, "recipient": None, "enc": encrypt_json(sections), "versions": [], "edits": [],
            "hidden_from_patient": True, "clinic_id": p["clinic_id"], "clinic_visit_id": vid, "created_at": _now(), "updated_at": _now()}}, upsert=True)
    await audit(p["clinic_id"], p["user"], p["roles"], "Brouillon de compte rendu", f"n° {v.get('tracking_number')}")
    return {"report": _rep_out(await _report(p, vid))}


async def _own_report(p: dict, rid: str) -> dict:
    doc = await db.medical_reports.find_one({"id": rid, "clinic_id": p["clinic_id"]}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Compte rendu introuvable.")
    if doc["doctor_user_id"] != p["user_id"]:
        raise HTTPException(403, "Seul le médecin auteur peut modifier ou signer ce compte rendu.")
    return doc


class SectionIn(BaseModel):
    title: str = Field(max_length=80)
    content: str = Field(max_length=8000)


class ReportIn(BaseModel):
    sections: list[SectionIn] = Field(min_length=1, max_length=20)


@router.put("/reports/{rid}")
async def save_report(rid: str, body: ReportIn, p: dict = Depends(clinic_access("reports", "w"))):
    doc = await _own_report(p, rid)
    if doc["status"] != "DRAFT":
        raise HTTPException(409, "Compte rendu signé : il ne se modifie plus. Créez une nouvelle version.")
    new = await db.medical_reports.find_one_and_update(
        {"id": rid, "version": doc["version"], "status": "DRAFT"},
        {"$set": {"enc": encrypt_json([s.model_dump() for s in body.sections]), "version": doc["version"] + 1, "updated_at": _now()},
         "$push": {"edits": {"version": doc["version"], "enc": doc["enc"], **_who(p)}}}, projection={"_id": 0}, return_document=True)
    if not new:
        raise HTTPException(409, "Le compte rendu vient d'être modifié : rechargez.")
    return {"report": _rep_out(new)}


@router.post("/reports/{rid}/sign")
async def sign_report(rid: str, p: dict = Depends(clinic_access("reports", "w"))):
    doc = await _own_report(p, rid)
    if doc["status"] != "DRAFT":
        raise HTTPException(409, "Compte rendu déjà signé.")
    now = _now()
    sig = hashlib.sha256(f"{doc['enc']}|{p['user_id']}|{now}|v{doc['version']}".encode()).hexdigest()
    await db.medical_reports.update_one({"id": rid, "status": "DRAFT"}, {"$set": {"status": "VALIDATED", "validated_at": now, "signature_hash": sig},
                                                                       "$push": {"versions": {"version": doc["version"], "enc": doc["enc"], "validated_at": now,
                                                                                              "signature_hash": sig, "signed_by": p["user"].get("name")}}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Compte rendu signé", f"version {doc['version']}")
    return {"report": _rep_out(await _own_report(p, rid))}


@router.post("/reports/{rid}/new-version")
async def new_version(rid: str, p: dict = Depends(clinic_access("reports", "w"))):
    doc = await _own_report(p, rid)
    if doc["status"] == "DRAFT":
        raise HTTPException(409, "Une version non signée est déjà en cours.")
    await db.medical_reports.update_one({"id": rid}, {"$set": {"status": "DRAFT", "version": doc["version"] + 1, "updated_at": _now()}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Nouvelle version de compte rendu", f"version {doc['version'] + 1}")
    return {"report": _rep_out(await _own_report(p, rid))}


@router.get("/reports/{rid}/print")
async def print_report(rid: str, p: dict = Depends(clinic_access("reports", "r"))):
    doc = await db.medical_reports.find_one({"id": rid, "clinic_id": p["clinic_id"]}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Compte rendu introuvable.")
    if not doc.get("versions"):
        raise HTTPException(409, NOT_SIGNED)
    from routers.prescriptions import _decrypt, _issuer_snapshot
    last = doc["versions"][-1]
    snap, _ = await _issuer_snapshot(doc["doctor_user_id"])
    m = await db.clinic_members.find_one({"clinic_id": p["clinic_id"], "user_id": doc["doctor_user_id"]}, {"specialty": 1, "signature_png": 1}) or {}
    c = p["clinic"]
    doctor = {"name": doc.get("doctor_name"), "onmg_number": (snap or {}).get("onmg_number") or "", "address": "", "phone": "", "district": "", "city": c.get("city") or "",
              "specialty": m.get("specialty") or (snap or {}).get("specialty") or "Médecin", "signature_png": m.get("signature_png") or (snap or {}).get("signature")}
    clinic = {"name": c["name"], "address": ", ".join(x for x in (c.get("address"), c.get("city"), c.get("country")) if x), "phone": c.get("phone") or "", "email": "", "approval_number": ""}
    items = []
    async for rx in db.prescriptions.find({"clinic_id": p["clinic_id"], "clinic_visit_id": doc["clinic_visit_id"], "status": {"$ne": "CANCELLED"}}, {"_id": 0}):
        items += _decrypt(rx).get("items") or []
    pat = await db.users.find_one({"_id": ObjectId(doc["patient_id"])}, {"name": 1, "birth_date": 1}) or {}
    await audit(p["clinic_id"], p["user"], p["roles"], "Compte rendu imprimé", f"version {last['version']}")
    return {"id": doc["id"], "kind": "compte_rendu", "label": report_ai.LABELS["compte_rendu"], "sections": decrypt_json(last["enc"]),
            "validated_version": last["version"], "validated_at": last["validated_at"], "signature_hash": last["signature_hash"],
            "verify_code": last["signature_hash"][:8].upper(), "clinic": clinic, "rx_items": items, "doctor": doctor, "recipient": None,
            "patient": {"name": pat.get("name"), "birth_date": pat.get("birth_date")}, "created_at": doc.get("created_at"),
            "unsigned_changes": doc["status"] == "DRAFT"}


@router.post("/reports/{rid}/share")
async def share_report(rid: str, p: dict = Depends(clinic_access("reports", "w"))):
    doc = await _own_report(p, rid)
    if not doc.get("versions"):
        raise HTTPException(409, NOT_SIGNED)
    await db.medical_reports.update_one({"id": rid}, {"$set": {"hidden_from_patient": False, "shared_at": _now(), **({"status": "SENT"} if doc["status"] != "DRAFT" else {})}})
    await _notify([doc["patient_id"]], f"Un document de {p['clinic']['name']} est disponible dans votre espace DocSoins.")
    await audit(p["clinic_id"], p["user"], p["roles"], "Compte rendu remis dans l'espace patient", f"version {doc['versions'][-1]['version']}")
    return {"report": _rep_out(await _own_report(p, rid))}


# ---------- Départ ----------

def _is_open(r: dict) -> bool:
    s, st = r["service"], r["status"]
    done = {"labo": ("prete", "non_faite"), "soins": ("faite", "non_faite"), "pharmacie": ("delivree", "non_faite")}[s]
    return st not in done + ("annulee",)


async def _open_items(p: dict, vid: str) -> list[dict]:
    rows = await p["repo"].find("clinic_requests", {"visit_id": vid}, {"service": 1, "status": 1}).to_list(50)
    return [{"service": r["service"], "service_label": SERVICE_LABEL[r["service"]], "status_label": REQUEST_LABELS[r["status"]]} for r in rows if _is_open(r)]


@router.get("/visits/{vid}/open-items")
async def open_items(vid: str, p: dict = Depends(clinic_access("tracking", "r"))):
    v = await _visit(p, vid)
    return {"items": await _open_items(p, vid), "status": v["status"], "status_label": VISIT_LABELS[v["status"]]}


class LeftIn(BaseModel):
    confirm: bool = False


@router.post("/visits/{vid}/left-early")
async def left_early(vid: str, body: LeftIn, p: dict = Depends(clinic_access("statuses", "w"))):
    if not body.confirm:
        raise HTTPException(400, "Confirmation obligatoire avant « Parti avant la fin ».")
    v = await _visit(p, vid)
    items = await _open_items(p, vid)
    out = await change_status(vid, StatusIn(status="parti_avant_la_fin"), p)
    f = {"id": str(uuid.uuid4()), "clinic_id": p["clinic_id"], "visit_id": vid, "tracking_number": v.get("tracking_number"), "patient_name": v.get("patient_name"),
         "items": items, "state": "a_suivre", **_who(p)}
    await db.clinic_followups.insert_one(dict(f))
    tn = v.get("tracking_number")
    await _alert(p, v.get("doctor_user_id"), vid, f"Patient {tn} parti avant la fin : à suivre après départ")
    await _notify(await _members(p, list({ROLE_OF[i["service"]] for i in items})), f"Patient {tn} parti avant la fin : à suivre après départ")
    await audit(p["clinic_id"], p["user"], p["roles"], "À suivre après départ", f"n° {tn} · {len(items)} élément(s) ouvert(s)")
    f.pop("_id", None)
    return {"visit": out, "followup": f}


@router.get("/followups")
async def followups(p: dict = Depends(clinic_access("tracking", "r"))):
    return {"items": await p["repo"].find("clinic_followups", {"state": "a_suivre"}, {"_id": 0, "clinic_id": 0, "request_ids": 0}).sort("at", -1).to_list(200)}


@router.post("/followups/{fid}/done")
async def followup_done(fid: str, p: dict = Depends(clinic_access("tracking", "w"))):
    await p["repo"].update("clinic_followups", {"id": fid}, {"$set": {"state": "fait", "done_by_name": p["user"].get("name"), "done_at": _now()}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Suivi après départ terminé", "")
    return {"ok": True}


# ---------- Récapitulatif pour la facturation (aucun montant) ----------

BILLING = {"a_verifier": "À vérifier", "aucun_ajustement": "Aucun ajustement", "facture_ajustee": "Facture ajustée"}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _recap(v: dict, reqs: list[dict]) -> dict:
    labs = care = meds = 0
    check = []
    for r in reqs:
        lines = decrypt_json(r["lines"]) or []
        if r["service"] == "labo":
            if r["status"] == "prete":
                labs += len(lines)
            elif r["status"] == "non_faite" or v["status"] in CLOSED_STATUSES:
                check.append("Analyse non faite")
        elif r["service"] == "soins":
            done = {d["line_id"] for d in r.get("doses", []) if d["status"] == "fait"}
            care += len(done) or (len(lines) if r["status"] == "faite" else 0)
            if any(d["status"] == "non_fait" for d in r.get("doses", [])) or r["status"] == "non_faite":
                check.append("Soin non réalisé")
        else:
            disp = r.get("dispensing") or {}
            meds += sum(1 for li in lines if (disp.get(li["id"]) or {}).get("delivered", 0) > 0)
            if r["status"] == "non_faite" or any((disp.get(li["id"]) or {}).get("state") in ("indisponible", "partiel") for li in lines) \
                    or (v["status"] in CLOSED_STATUSES and r["status"] != "delivree"):
                check.append("Médicament non délivré")
    consult = any(h.get("status") == "en_consultation" for h in v.get("history", []))
    summary = (["Consultation"] if consult else []) + ([_plural(labs, "analyse", "analyses")] if labs else []) \
        + ([_plural(care, "soin", "soins")] if care else []) + ([_plural(meds, "médicament", "médicaments")] if meds else [])
    return {"summary": summary, "to_check": sorted(set(check))}


@router.get("/billing")
async def billing(date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), p: dict = Depends(clinic_access("billing", "r"))):
    day = date or _today(p)
    yday = _yday(p) if not date else None
    vs = await p["repo"].find("clinic_visits", {"date": {"$in": [x for x in (day, yday) if x]}, "status": {"$ne": "a_venir"}}).sort([("date", 1), ("tracking_number", 1)]).to_list(500)
    ids = [v["id"] for v in vs]
    reqs = await p["repo"].find("clinic_requests", {"visit_id": {"$in": ids}, "status": {"$ne": "annulee"}}).to_list(2000)
    marks = {b["visit_id"]: b for b in await p["repo"].find("clinic_billing", {"visit_id": {"$in": ids}}).to_list(500)}
    items = []
    for v in vs:
        rc = _recap(v, [r for r in reqs if r["visit_id"] == v["id"]])
        b = marks.get(v["id"]) or {}
        st = b.get("status") or "a_verifier"
        if v["date"] != day and st != "a_verifier":
            continue
        items.append({"visit_id": v["id"], "yesterday": v["date"] != day, "tracking_number": v.get("tracking_number"), "patient_name": v.get("patient_name"), "visit_status": VISIT_LABELS[v["status"]],
                      **rc, "status": st, "status_label": BILLING[st], "by_name": b.get("by_name"), "at": b.get("at")})
    return {"date": day, "items": items, "labels": BILLING}


class BillingIn(BaseModel):
    status: str = Field(pattern="^(a_verifier|aucun_ajustement|facture_ajustee)$")


@router.post("/billing/{vid}")
async def billing_set(vid: str, body: BillingIn, p: dict = Depends(clinic_access("billing", "w"))):
    v = await _visit(p, vid)
    await db.clinic_billing.update_one({"clinic_id": p["clinic_id"], "visit_id": vid}, {"$set": {"status": body.status, **_who(p)}}, upsert=True)
    await audit(p["clinic_id"], p["user"], p["roles"], "Facturation", f"n° {v.get('tracking_number')} · {BILLING[body.status]}")
    return {"ok": True, "status": body.status, "status_label": BILLING[body.status]}


# ---------- Tableaux de bord et parcours (aucun contenu médical) ----------

def _ts(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp()


@router.get("/dashboard")
async def dashboard(p: dict = Depends(clinic_access("activity", "r"))):
    day = _today(p)
    now = datetime.now(timezone.utc).timestamp()
    vs = await p["repo"].find("clinic_visits", day_q(p)).to_list(1000)
    reqs = await p["repo"].find("clinic_requests", {"created_at": {"$gte": day}}, {"lines": 0, "note": 0, "comments": 0, "results": 0, "result_versions": 0, "clinical_info": 0}).to_list(3000)
    late = [r for r in reqs if r["status"] in ("recue", "en_cours", "a_valider") and now - _ts(r["created_at"]) > 3600]
    durs: dict[str, list[float]] = {}
    patients = []
    for v in vs:
        h = sorted(v.get("history") or [], key=lambda e: e["at"])
        for a, b in zip(h, h[1:]):
            durs.setdefault(a["status"], []).append((_ts(b["at"]) - _ts(a["at"])) / 60)
        if v["status"] in CLOSED_STATUSES or v["status"] == "a_venir":
            continue
        since = h[-1]["at"] if h else v.get("created_at")
        vr = [r for r in reqs if r["visit_id"] == v["id"]]
        blocks = [f"{SERVICE_LABEL[r['service']]} en retard" for r in late if r["visit_id"] == v["id"]] \
            + [f"{SERVICE_LABEL[r['service']]} : {REQUEST_LABELS[r['status']]}" for r in vr if r["status"] in ("non_faite", "partielle")]
        patients.append({"visit_id": v["id"], "yesterday": v["date"] < day, "tracking_number": v.get("tracking_number"), "patient_name": v.get("patient_name"), "doctor_name": v.get("doctor_name"),
                         "status_label": VISIT_LABELS[v["status"]], "since": since, "minutes": round((now - _ts(since)) / 60) if since else None, "blocks": blocks})
    patients.sort(key=lambda x: (not x["yesterday"], -(x["minutes"] or 0)))
    last = await p["repo"].find("clinic_audit", None, {"_id": 0, "action": 1, "user_name": 1, "at": 1}).sort("at", -1).limit(12).to_list(12)
    fs = await p["repo"].find("clinic_followups", {"kind": "resultat_attendu", "result_ready": False}).sort("left_at", 1).to_list(200)
    open_reqs = await p["repo"].find("clinic_requests", {"id": {"$in": [i for f in fs for i in f["request_ids"]]}, "status": {"$in": ["recue", "en_cours", "a_valider", "partielle"]}},
                                     {"id": 1, "created_at": 1}).to_list(500)
    after = [{"visit_id": f["visit_id"], "tracking_number": f.get("tracking_number"), "patient_name": f.get("patient_name"), "minutes": round((now - _ts(f["left_at"])) / 60),
              "late": any(r["id"] in f["request_ids"] and now - _ts(r["created_at"]) > 3600 for r in open_reqs)} for f in fs]
    return {"after_departure": after,"tiles": {"visits": sum(v["status"] != "a_venir" for v in vs), "requests": len(reqs),
                      "results_ready": sum(r["service"] == "labo" and r["status"] == "prete" for r in reqs),
                      "delivered": sum(r["service"] == "pharmacie" and r["status"] == "delivree" for r in reqs), "late": len(late)},
            "durations": [{"step": VISIT_LABELS[k], "minutes": round(sum(x) / len(x))} for k, x in durs.items() if x and k in VISIT_LABELS],
            "patients": patients, "last_actions": last}


@router.get("/visits/{vid}/journey")
async def journey(vid: str, p: dict = Depends(clinic_access("tracking", "r"))):
    v = await _visit(p, vid)
    ev = [{"at": e["at"], "label": VISIT_LABELS.get(e["status"], e["status"]), "by_name": e.get("by_name"), "role": e.get("role")} for e in v.get("history") or []]
    async for r in db.clinic_requests.find({"clinic_id": p["clinic_id"], "visit_id": vid}, {"service": 1, "history": 1, "result_versions.version": 1,
                                                                                          "result_versions.visa_name": 1, "result_versions.visa_at": 1, "pharma_visa_name": 1, "pharma_visa_at": 1}):
        s = SERVICE_LABEL[r["service"]]
        ev += [{"at": e["at"], "label": f"{s} : {REQUEST_LABELS[e['status']]}", "by_name": e.get("by_name"), "role": e.get("role")} for e in r.get("history") or []]
        ev += [{"at": x["visa_at"], "label": f"{s} : résultat validé (version {x['version']})", "by_name": x["visa_name"], "role": "Visa"} for x in r.get("result_versions") or []]
        if r.get("pharma_visa_at"):
            ev.append({"at": r["pharma_visa_at"], "label": f"{s} : délivrance terminée", "by_name": r["pharma_visa_name"], "role": "Visa"})
    ev.sort(key=lambda e: e["at"])
    return {"tracking_number": v.get("tracking_number"), "patient_name": v.get("patient_name"), "status_label": VISIT_LABELS[v["status"]], "events": ev}
