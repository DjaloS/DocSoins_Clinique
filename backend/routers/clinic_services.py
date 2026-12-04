"""DocSoins Clinique (A3) : espaces Laboratoire, Soins infirmiers et Pharmacie. Même modèle de demande, statuts, versions et journal qu'A2."""
import asyncio
import re
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from clinic_catalogs import norm
from clinic_permissions import REQUEST_LABELS, service_of, title_name
from database import db
from routers.clinic_consult import _allergies, _now, _request, _who, exam_number, proposal_out
from routers.clinic_mode import audit, clinic_access, seats_of, seats_used
from security import decrypt_bytes, decrypt_json, encrypt_bytes, encrypt_json
from storage import APP_NAME, get_object, put_object

router = APIRouter(prefix="/api/clinic", tags=["clinic-services"])

CRITICAL_DEFAULTS = {
    "potassium": {"label": "Potassium", "low": 2.5, "high": 6.0, "unit": "mmol/L", "aliases": ["kaliemie"], "exclude": []},
    "glycemie": {"label": "Glycémie", "low": 0.40, "high": 4.0, "unit": "g/L", "aliases": [], "exclude": []},
    "hemoglobine": {"label": "Hémoglobine", "low": 7.0, "high": None, "unit": "g/dL", "aliases": [], "exclude": ["glyquee", "hba1c"]},
}
CRITICAL_REASONS = ("Valeur contrôlée sur un second prélèvement", "Médecin prévenu par téléphone", "Valeur connue chez ce patient")
UNDONE_REASONS = ("Patient absent", "Refus du patient", "Produit indisponible", "Autre")
UNAVAILABLE_REASONS = ("Rupture de stock", "Produit non référencé", "Dosage non disponible")


async def _notify(user_ids: list[str], title: str, body: str) -> None:
    for uid in {u for u in user_ids if u}:
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "title": title, "body": body, "read": False, "created_at": _now()})


async def _alert(p: dict, r: dict, text: str, kind: str = "info") -> None:
    """Bandeau dans l'espace du médecin + notification, sans contenu médical."""
    if not r.get("doctor_user_id"):
        return
    await db.clinic_alerts.insert_one({"id": str(uuid.uuid4()), "clinic_id": p["clinic_id"], "doctor_user_id": r["doctor_user_id"],
                                       "visit_id": r["visit_id"], "text": text, "kind": kind, "read": False, "at": _now()})
    await _notify([r["doctor_user_id"]], "DocSoins Clinique", text)


async def _set_status(p: dict, r: dict, status: str, extra: dict | None = None) -> dict:
    new = await p["repo"].update("clinic_requests", {"id": r["id"]}, {"$set": {"status": status, **(extra or {})}, "$push": {"history": {"status": status, **_who(p)}}})
    if status != r["status"]:
        await audit(p["clinic_id"], p["user"], p["roles"], "Statut de demande modifié", f"n° {r.get('tracking_number')} · {REQUEST_LABELS[status]}")
    if status in ("faite", "delivree", "non_faite") and status != r["status"]:
        from routers.clinic_loop import back_if_done
        await back_if_done(p, r)
    return new


def _base(r: dict) -> dict:
    return {k: r.get(k) for k in ("id", "visit_id", "tracking_number", "patient_name", "priority", "status", "version", "created_at", "external", "by_name", "history")} | {
        "patient_name": title_name(r.get("patient_name")),
        "status_label": REQUEST_LABELS[r["status"]], "lines": decrypt_json(r.get("lines")) or [], "note": decrypt_json(r.get("note")) or "",
        "comments": [{**{k: c.get(k) for k in ("id", "line_id", "by_name", "role", "at", "from_service")}, "text": decrypt_json(c["text"])} for c in r.get("comments", [])]}


async def _member(p: dict) -> dict:
    return await db.clinic_members.find_one({"clinic_id": p["clinic_id"], "user_id": p["user_id"]}, {"_id": 0}) or {}


# ---------- Laboratoire ----------

LAB_TABS = {"analyses": "Analyses", "patients": "Patients", "messages": "Messages"}


def lab_tabs(p: dict, m: dict | None = None) -> dict:
    """Responsable : tout. Agent : espaces activés par le responsable (Équipe et Valider jamais délégués)."""
    m = m or p["member"]
    if m.get("level") == "responsable" or m.get("roles") != ["laboratoire"]:
        return {t: True for t in LAB_TABS}
    return {t: (m.get("lab_tabs") or {}).get(t, True) is not False for t in LAB_TABS}


def _lab_need(p: dict, tab: str) -> None:
    if not lab_tabs(p)[tab]:
        raise HTTPException(403, "Accès coupé par le responsable du laboratoire.")


def _head_lab(p: dict) -> None:
    if p["member"].get("level") != "responsable" or service_of(p["member"]) != "laboratoire":
        raise HTTPException(403, "Réservé au responsable du laboratoire.")

def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _thresholds(p: dict) -> dict:
    return {**CRITICAL_DEFAULTS, **(p["clinic"].get("lab_critical") or {})}


def _critical(p: dict, analyte: str, value: float | None) -> str | None:
    if value is None:
        return None
    a = norm(analyte)
    for key, t in _thresholds(p).items():
        if (key in a or any(al in a for al in t.get("aliases", []))) and not any(x in a for x in t.get("exclude", [])):
            if (t.get("low") is not None and value <= t["low"]) or (t.get("high") is not None and value >= t["high"]):
                return t["label"]
    return None


def _lab_out(p: dict, r: dict) -> dict:
    out = _base(r)
    out["clinical_info"] = decrypt_json(r.get("clinical_info")) or ""
    out["results"] = decrypt_json(r.get("results")) or []
    out["result_versions"] = [{**{k: x.get(k) for k in ("version", "visa_name", "visa_at", "critical_reason", "corrected")}, "rows": decrypt_json(x["rows"]),
                               "comment": decrypt_json(x.get("comment")) or ""} for x in r.get("result_versions", [])]
    out["critical"] = [x["analyte"] for x in out["results"] if x.get("critical")]
    out["off"] = sum(1 for x in out["results"] if x.get("flag"))
    out["photos"] = photos_out(r)
    out["exam_number"] = r.get("exam_number")
    out["comment"] = decrypt_json(r.get("lab_comment")) or ""
    out["undone_reason"] = decrypt_json(r.get("undone_reason")) or ""
    hist = r.get("history", [])
    pick = lambda s: next(({"by_name": h.get("by_name"), "at": h.get("at")} for h in reversed(hist) if h.get("status") == s), None)  # noqa: E731
    out["sample"], out["entered"] = pick("en_cours"), pick("a_valider")
    return out


def _age(birth: str | None) -> int | None:
    if not birth:
        return None
    b, t = birth[:10], datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return int(t[:4]) - int(b[:4]) - (t[5:] < b[5:])


def _age_days(birth: str | None) -> int | None:
    try:
        return (datetime.now(timezone.utc).date() - datetime.fromisoformat(birth[:10]).date()).days
    except (TypeError, ValueError):
        return None


async def _enrich(p: dict, items: list[dict], raw: list[dict]) -> list[dict]:
    """Patient (DS-ID, sexe, âge) et médecin pour distinguer les homonymes ; aucun montant."""
    from bson import ObjectId
    ids = {r.get("patient_id") for r in raw} | {r.get("doctor_user_id") for r in raw}
    oids = [ObjectId(i) for i in ids if i and ObjectId.is_valid(i)]
    users = {str(u["_id"]): u async for u in db.users.find({"_id": {"$in": oids}}, {"name": 1, "ds_code": 1, "sex": 1, "birth_date": 1})}
    for o, r in zip(items, raw):
        u = users.get(r.get("patient_id")) or {}
        o["patient"] = {"ds_code": u.get("ds_code"), "sex": u.get("sex"), "age": _age(u.get("birth_date")), "age_days": _age_days(u.get("birth_date"))}
        o["doctor_name"] = (users.get(r.get("doctor_user_id")) or {}).get("name")
    return items


async def _params(p: dict, lines: list[dict]) -> dict:
    """Fiche et paramètres (unité, référence) de chaque analyse demandée, depuis le catalogue de la clinique."""
    names = [li["name"] for li in lines]
    cat = {c["name"]: c for c in await db.clinic_catalog.find({"clinic_id": p["clinic_id"], "kind": "lab", "name": {"$in": names}}, {"_id": 0}).to_list(200)}
    return {li["id"]: {"sheet": (cat.get(li["name"]) or {}).get("sheet") or (cat.get(li["name"]) or {}).get("family") or "Autres",
                       "params": (cat.get(li["name"]) or {}).get("params") or [{"name": li["name"], "unit": "", "ref_low": "", "ref_high": ""}]}
            for li in lines}


def photos_out(r: dict) -> list[dict]:
    return [{k: x.get(k) for k in ("id", "by_name", "role", "at", "content_type", "filename", "replaced_by_name", "replaced_at")} | {"replaced": bool(x.get("replaced_at"))}
            for x in r.get("photos", [])]


PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif", "application/pdf"}


@router.post("/lab/requests/{rid}/photo")
async def lab_photo(rid: str, file: UploadFile = File(...), replace: str | None = Form(None), p: dict = Depends(clinic_access("lab_results", "w"))):
    """Résultat importé (photo, scan ou PDF) : chiffré (AES-256-GCM) avant stockage. Part « À valider » ; remplaçable avant validation."""
    r = await _request(p, rid)
    if r["service"] != "labo" or r["status"] not in ("en_cours", "a_valider", "partielle"):
        raise HTTPException(409, "Import possible seulement après le prélèvement et avant la validation.")
    if replace and not any(x["id"] == replace and not x.get("replaced_at") for x in r.get("photos", [])):
        raise HTTPException(404, "Document à remplacer introuvable.")
    ctype = (file.content_type or "").lower()
    if ctype not in PHOTO_TYPES:
        raise HTTPException(400, "Image (JPG, PNG, WEBP, HEIC) ou PDF uniquement.")
    data = await file.read()
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(400, "Fichier vide ou trop lourd (10 Mo maximum).")
    pid = str(uuid.uuid4())
    try:
        stored = await asyncio.to_thread(put_object, f"{APP_NAME}/clinic/{p['clinic_id']}/lab/{rid}/{pid}.bin", encrypt_bytes(data), "application/octet-stream")
    except Exception:
        raise HTTPException(502, "Échec de l'envoi de la photo, réessayez.")
    doc = {"id": pid, "path": stored["path"], "content_type": ctype, "filename": (file.filename or "")[:120], **_who(p)}
    new = await p["repo"].update("clinic_requests", {"id": rid}, {"$push": {"photos": doc}})
    if replace:
        new = await p["repo"].update("clinic_requests", {"id": rid, "photos.id": replace},
                                     {"$set": {"photos.$.replaced_at": doc["at"], "photos.$.replaced_by_name": doc["by_name"], "photos.$.replaced_with": pid}})
    if new["status"] != "a_valider":
        new = await _set_status(p, new, "a_valider")
    await audit(p["clinic_id"], p["user"], p["roles"], "Résultat importé remplacé" if replace else "Résultat importé", f"n° {r.get('tracking_number')}")
    return _lab_out(p, new)


@router.get("/lab/requests/{rid}/photos/{pid}")
async def lab_photo_get(rid: str, pid: str, p: dict = Depends(clinic_access("lab_results", "r"))):
    r = await _request(p, rid)
    ph = next((x for x in r.get("photos", []) if x["id"] == pid), None)
    if r["service"] != "labo" or not ph:
        raise HTTPException(404, "Photo introuvable.")
    raw, _ = await asyncio.to_thread(get_object, ph["path"])
    await audit(p["clinic_id"], p["user"], p["roles"], "Lecture d'une photo de résultat", f"n° {r.get('tracking_number')}")
    return Response(content=decrypt_bytes(raw), media_type=ph["content_type"], headers={"Cache-Control": "no-store"})


LAB_FILTERS = {"tout": None, "saisir": ["recue", "en_cours", "partielle"], "valider": ["a_valider"], "rendus": ["prete"], "non_faites": ["non_faite"]}


@router.get("/lab/requests")
async def lab_list(filter: str = Query("tout", pattern="^(tout|saisir|valider|rendus|non_faites)$"), offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50),
                   p: dict = Depends(clinic_access("lab_requests", "r"))):
    """Accueil du laboratoire : 4 compteurs, filtres, urgences en tête, pagination. « Rendus » = rendus aujourd'hui, comme le compteur."""
    from routers.clinic_visits import _today
    _lab_need(p, "analyses")
    rows = await p["repo"].find("clinic_requests", {"service": "labo", "status": {"$ne": "annulee"}}).to_list(1000)
    today = _today(p)
    done_today = lambda r: r["status"] == "prete" and any(h.get("status") == "prete" and (h.get("at") or "") >= today for h in r.get("history", []))  # noqa: E731
    counts = {"attente": sum(r["status"] == "recue" for r in rows), "cours": sum(r["status"] in ("en_cours", "partielle") for r in rows),
              "valider": sum(r["status"] == "a_valider" for r in rows), "rendus": sum(done_today(r) for r in rows)}
    tabs = {k: (len(rows) if v is None else sum(r["status"] in v for r in rows)) for k, v in LAB_FILTERS.items()}
    tabs["rendus"] = counts["rendus"]
    keep = LAB_FILTERS[filter]
    sel = [r for r in rows if (keep is None or r["status"] in keep) and (filter != "rendus" or done_today(r))
           and not (filter == "tout" and r["status"] in ("prete", "non_faite") and not done_today(r))]
    closed = ("prete", "non_faite")
    active = sorted([r for r in sel if r["status"] not in closed], key=lambda r: (r.get("priority") != "urgente", r["created_at"]))
    ended = sorted([r for r in sel if r["status"] in closed], key=lambda r: r["history"][-1].get("at") or "", reverse=True)
    page = (active + ended)[offset:offset + limit]
    items = await _enrich(p, [_lab_out(p, r) for r in page], page)
    return {"items": items, "total": len(sel), "counts": counts, "tabs": tabs, "can_validate": bool((await _member(p)).get("can_validate_lab")),
            "critical_reasons": CRITICAL_REASONS}


@router.get("/lab/requests/{rid}")
async def lab_sheet(rid: str, p: dict = Depends(clinic_access("lab_requests", "r"))):
    _lab_need(p, "analyses")
    r = await _request(p, rid)
    if r["service"] != "labo":
        raise HTTPException(403, "Accès refusé : cette demande n'est pas destinée au laboratoire.")
    out = (await _enrich(p, [_lab_out(p, r)], [r]))[0]
    out["sheets"] = await _params(p, out["lines"])
    out["can_validate"] = bool((await _member(p)).get("can_validate_lab"))
    out["critical_reasons"] = CRITICAL_REASONS
    return out


class ResultRow(BaseModel):
    line_id: str
    analyte: str = Field(min_length=1, max_length=120)
    value: str = Field(max_length=40)
    unit: str = Field(default="", max_length=20)
    ref_low: str = Field(default="", max_length=20)
    ref_high: str = Field(default="", max_length=20)


class ResultsIn(BaseModel):
    rows: list[ResultRow]
    comment: str = Field(default="", max_length=500)
    draft: bool = False


def _rows(p: dict, rows: list[ResultRow]) -> list[dict]:
    out = []
    for x in rows:
        v, lo, hi = _num(x.value), _num(x.ref_low), _num(x.ref_high)
        flag = "bas" if v is not None and lo is not None and v < lo else "haut" if v is not None and hi is not None and v > hi else ""
        out.append({**x.model_dump(), "flag": flag, "critical": _critical(p, x.analyte, v)})
    return out


@router.put("/lab/requests/{rid}/results")
async def lab_results(rid: str, body: ResultsIn, p: dict = Depends(clinic_access("lab_results", "w"))):
    r = await _request(p, rid)
    if r["service"] != "labo" or r["status"] not in ("en_cours", "a_valider", "partielle"):
        raise HTTPException(409, "Marquez d'abord la demande « En cours (prélevé) ».")
    rows = _rows(p, body.rows)
    extra = {"results": encrypt_json(rows), "lab_comment": encrypt_json(body.comment)}
    if body.draft:
        new = await p["repo"].update("clinic_requests", {"id": rid}, {"$set": extra})
        await audit(p["clinic_id"], p["user"], p["roles"], "Brouillon de résultat", f"n° {r.get('exam_number') or r.get('tracking_number')}")
        return _lab_out(p, new)
    new = await _set_status(p, r, "a_valider", extra)
    if r["status"] != "a_valider":
        heads = [m["user_id"] async for m in db.clinic_members.find({"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": "laboratoire", "can_validate_lab": True}, {"user_id": 1}) if m["user_id"] != p["user_id"]]
        await _notify(heads, "Résultat à valider", f"Résultat à valider pour le patient {r.get('tracking_number')}")
    crit = [x for x in rows if x["critical"]]
    if crit and not r.get("critical_alerted"):
        await p["repo"].update("clinic_requests", {"id": rid}, {"$set": {"critical_alerted": True}})
        await _alert(p, r, f"Valeur critique pour le patient {r.get('tracking_number')} : résultat à consulter")
    return _lab_out(p, new)


class ValidateIn(BaseModel):
    critical_reason: str | None = None
    rows: list[ResultRow] | None = None
    comment: str | None = Field(default=None, max_length=500)


async def _validate(p: dict, r: dict, rows: list[dict], reason: str | None, corrected: bool, comment: str | None = None) -> dict:
    if not (await _member(p)).get("can_validate_lab"):
        raise HTTPException(403, "Validation réservée au responsable du laboratoire.")
    crit = [x["analyte"] for x in rows if x["critical"]]
    if crit and reason not in CRITICAL_REASONS:
        raise HTTPException(409, {"code": "CRITICAL", "analytes": crit, "reasons": CRITICAL_REASONS,
                                  "message": f"Valeur critique ({', '.join(crit)}) : confirmez avec un motif avant de valider."})
    n = len(r.get("result_versions", [])) + 1
    com = comment if comment is not None else (decrypt_json(r.get("lab_comment")) or "")
    ver = {"version": n, "rows": encrypt_json(rows), "visa_by": p["user_id"], "visa_name": p["user"].get("name"), "visa_at": _now(),
           "critical_reason": reason if crit else None, "corrected": corrected, "comment": encrypt_json(com)}
    new = await p["repo"].update("clinic_requests", {"id": r["id"]}, {"$push": {"result_versions": ver}, "$set": {"results": encrypt_json(rows), "lab_comment": encrypt_json(com)}})
    new = await _set_status(p, new, "prete")
    await audit(p["clinic_id"], p["user"], p["roles"], "Résultat corrigé" if corrected else "Résultat validé",
                f"n° {r.get('tracking_number')} · version {n}" + (f" · valeur critique confirmée : {reason}" if crit else ""))
    if corrected:
        await _alert(p, r, f"Résultat rectifié pour le patient {r.get('tracking_number')} (version {n})", "results")
    elif crit:
        await _alert(p, r, f"Valeur critique validée pour le patient {r.get('tracking_number')}", "results")
    from routers.clinic_loop import results_ready
    await results_ready(p, r, corrected)
    return new


@router.post("/lab/requests/{rid}/validate")
async def lab_validate(rid: str, body: ValidateIn, p: dict = Depends(clinic_access("lab_results", "w"))):
    """Validation par le responsable : depuis « À valider », ou directement depuis la saisie (valeurs envoyées avec la demande)."""
    r = await _request(p, rid)
    ok = ("a_valider", "en_cours", "partielle") if body.rows else ("a_valider",)
    if r["service"] != "labo" or r["status"] not in ok:
        raise HTTPException(409, "Seule une demande en cours de saisie ou « À valider » peut être validée.")
    rows = _rows(p, body.rows) if body.rows else decrypt_json(r.get("results")) or []
    return _lab_out(p, await _validate(p, r, rows, body.critical_reason, False, body.comment))


@router.post("/lab/requests/{rid}/correct")
async def lab_correct(rid: str, body: ValidateIn, p: dict = Depends(clinic_access("lab_results", "w"))):
    """Correction après validation : nouvelle version, la précédente est conservée avec son visa et son heure."""
    r = await _request(p, rid)
    if r["service"] != "labo" or r["status"] != "prete" or not body.rows:
        raise HTTPException(409, "Seul un résultat validé peut être corrigé.")
    return _lab_out(p, await _validate(p, r, _rows(p, body.rows), body.critical_reason, True, body.comment))


class NotDoneIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/lab/requests/{rid}/not-done")
async def lab_not_done(rid: str, body: NotDoneIn, p: dict = Depends(clinic_access("lab_results", "w"))):
    """Analyse non réalisée : motif obligatoire, médecin informé, non facturée à la Caisse."""
    r = await _request(p, rid)
    if r["service"] != "labo" or r["status"] not in ("recue", "en_cours", "a_valider", "partielle"):
        raise HTTPException(409, "Seule une analyse pas encore rendue peut être déclarée non réalisée.")
    new = await _set_status(p, r, "non_faite", {"undone_reason": encrypt_json(body.reason.strip())})
    await _alert(p, r, f"Analyse non réalisée pour le patient {r.get('tracking_number')} : {body.reason.strip()}", "results")
    return _lab_out(p, new)


class ExternalIn(BaseModel):
    visit_id: str
    items: list[str] = Field(min_length=1, max_length=40)
    clinical_info: str = Field(default="", max_length=500)


@router.post("/lab/external")
async def lab_external(body: ExternalIn, p: dict = Depends(clinic_access("lab_requests", "w"))):
    """Visite « Labo seul » : le laboratoire saisit les analyses de l'ordonnance externe."""
    v = await p["repo"].find_one("clinic_visits", {"id": body.visit_id})
    if not v or v.get("kind") != "labo_externe":
        raise HTTPException(404, "Visite « Labo seul » introuvable.")
    if await p["repo"].find_one("clinic_requests", {"visit_id": v["id"], "service": "labo"}, {"id": 1}):
        raise HTTPException(409, "Les analyses de cette visite sont déjà enregistrées.")
    cat = {i["name"]: i for i in await db.clinic_catalog.find({"clinic_id": p["clinic_id"], "kind": "lab"}, {"_id": 0}).to_list(500)}
    lines = [{"id": str(uuid.uuid4()), "name": n, "tube": cat.get(n, {}).get("tube"), "tube_label": cat.get(n, {}).get("tube_label"), "off_list": n not in cat}
             for n in body.items]
    doc = {"id": str(uuid.uuid4()), "visit_id": v["id"], "tracking_number": v.get("tracking_number"), "exam_number": await exam_number(p), "patient_id": v["patient_id"],
           "patient_name": title_name(v.get("patient_name")), "doctor_user_id": None, "service": "labo", "external": True, "lines": encrypt_json(lines),
           "clinical_info": encrypt_json(body.clinical_info), "priority": "normale", "note": encrypt_json(""), "status": "recue", "version": 1,
           "versions": [], "history": [{"status": "recue", **_who(p)}], "comments": [], "by_name": p["user"].get("name"), "created_at": _now()}
    await p["repo"].insert("clinic_requests", doc)
    await audit(p["clinic_id"], p["user"], p["roles"], "Ordonnance externe enregistrée", f"n° {v.get('tracking_number')} · {len(lines)} analyse(s)")
    return _lab_out(p, doc)


@router.get("/lab/external-visits")
async def lab_external_visits(p: dict = Depends(clinic_access("lab_requests", "w"))):
    from routers.clinic_visits import _today
    vs = await p["repo"].find("clinic_visits", {"date": _today(p), "kind": "labo_externe", "active": True}).to_list(200)
    done = set(await db.clinic_requests.distinct("visit_id", {"clinic_id": p["clinic_id"], "service": "labo"}))
    return {"items": [{"id": v["id"], "patient_name": title_name(v.get("patient_name")), "tracking_number": v.get("tracking_number")} for v in vs if v["id"] not in done]}


@router.get("/lab/requests/{rid}/print")
async def lab_print(rid: str, p: dict = Depends(clinic_access("lab_results", "r"))):
    r = await _request(p, rid)
    if r["service"] != "labo" or not r.get("result_versions"):
        raise HTTPException(409, "Aucun résultat validé à imprimer.")
    last = r["result_versions"][-1]
    c = p["clinic"]
    return {"clinic_name": c["name"], "clinic_address": ", ".join(x for x in (c.get("address"), c.get("city"), c.get("country")) if x),
            "tracking_number": r.get("tracking_number"), "patient_name": title_name(r.get("patient_name")), "version": last["version"],
            "visa_name": last["visa_name"], "visa_at": last["visa_at"], "rows": decrypt_json(last["rows"]), "external": bool(r.get("external"))}


class CriticalIn(BaseModel):
    thresholds: dict[str, dict]


@router.get("/lab/critical")
async def lab_critical(p: dict = Depends(clinic_access("lab_results", "r"))):
    return {"thresholds": _thresholds(p)}


@router.put("/lab/critical")
async def lab_critical_set(body: CriticalIn, p: dict = Depends(clinic_access("lab_results", "w"))):
    if not (await _member(p)).get("can_validate_lab"):
        raise HTTPException(403, "Seuils modifiables par le responsable du laboratoire.")
    clean = {k: {"label": t.get("label") or k, "low": _num(t.get("low")), "high": _num(t.get("high")), "unit": str(t.get("unit") or "")[:20],
                 "aliases": [norm(a) for a in t.get("aliases", [])][:5], "exclude": [norm(a) for a in t.get("exclude", [])][:5]}
             for k, t in body.thresholds.items() if re.fullmatch(r"[a-z0-9 ]{2,40}", norm(k))}
    await db.clinic_tenants.update_one({"id": p["clinic_id"]}, {"$set": {"lab_critical": clean}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Seuils critiques modifiés", f"{len(clean)} examen(s)")
    return {"thresholds": {**CRITICAL_DEFAULTS, **clean}}


# ---------- Soins infirmiers ----------

def _vital_flags(v: dict) -> list[str]:
    f = []
    t, s, pl = _num(v.get("temp")), _num(v.get("spo2")), _num(v.get("pouls"))
    sys_ = _num((v.get("ta") or "").split("/")[0])
    if t is not None and (t >= 38 or t < 35.5):
        f.append("Température")
    if s is not None and s < 94:
        f.append("SpO2")
    if pl is not None and (pl > 110 or pl < 50):
        f.append("Pouls")
    if sys_ is not None:
        mmhg = sys_ * 10 if sys_ < 40 else sys_
        if mmhg >= 160 or mmhg < 90:
            f.append("Tension")
    return f


# Seuils adultes indicatifs, réglables par la clinique, à valider par son médecin (pas un avis médical).
VITAL_DEFAULTS = {"sys": ("Tension systolique", 90, 140, "mmHg"), "dia": ("Tension diastolique", 60, 90, "mmHg"), "pouls": ("Pouls", 50, 100, "/min"),
                  "temp": ("Température", 36, 37.5, "°C"), "spo2": ("SpO2", 94, None, "%"), "glyc": ("Glycémie capillaire", 0.7, 1.4, "g/L"),
                  "imc": ("IMC", 18.5, 30, "")}


def vital_thresholds(clinic: dict) -> dict:
    own = clinic.get("vital_thresholds") or {}
    return {k: {"label": d[0], "low": own.get(k, {}).get("low", d[1]), "high": own.get(k, {}).get("high", d[2]), "unit": d[3]} for k, d in VITAL_DEFAULTS.items()}


def vital_alerts(vals: dict, th: dict) -> list[dict]:
    nums = {"pouls": vals.get("pouls"), "temp": vals.get("temp"), "spo2": vals.get("spo2"), "glyc": vals.get("glyc"), "imc": vals.get("imc")}
    if "/" in (vals.get("ta") or ""):
        nums["sys"], nums["dia"] = vals["ta"].split("/", 1)
    out = []
    for k, raw in nums.items():
        x, t = _num(raw), th[k]
        if x is None:
            continue
        if k in ("sys", "dia") and x < 40:
            x *= 10
        if t["low"] is not None and x < t["low"]:
            out.append({"key": k, "label": t["label"], "level": "bas"})
        elif t["high"] is not None and x > t["high"]:
            out.append({"key": k, "label": t["label"], "level": "eleve"})
    return out


@router.get("/nursing/thresholds")
async def nursing_thresholds(p: dict = Depends(clinic_access())):
    return {"thresholds": vital_thresholds(p["clinic"]), "note": "Valeurs adultes indicatives, à valider par le médecin de la clinique."}


class ThresholdsIn(BaseModel):
    thresholds: dict[str, dict]


@router.put("/nursing/thresholds")
async def nursing_thresholds_set(body: ThresholdsIn, p: dict = Depends(clinic_access())):
    if not {"directeur", "administratrice"} & set(p["roles"]):
        raise HTTPException(403, "Seuils réglables par le directeur ou l'administratrice.")
    clean = {k: {"low": _num(t.get("low")), "high": _num(t.get("high"))} for k, t in body.thresholds.items() if k in VITAL_DEFAULTS}
    await db.clinic_tenants.update_one({"id": p["clinic_id"]}, {"$set": {"vital_thresholds": clean}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Seuils des constantes modifiés", f"{len(clean)} seuil(s)")
    return {"thresholds": vital_thresholds({"vital_thresholds": clean})}


# ---------- Espace infirmier : salle de soins, messages, équipe (aucun montant) ----------

NURSE_TABS = {"salle": "Salle de soins", "patients": "Patients", "messages": "Messages"}
DAY = r"^\d{4}-\d{2}-\d{2}$"
TN = re.compile(r"(\d{6}-\d{3})")
JOURNAL = {"Préparation commencée": "prep_start", "Constantes saisies": "prep_done", "Prise visée": None}
JLABEL = {"prep_start": "Préparation commencée", "prep_done": "Préparation terminée", "care_done": "Soin réalisé", "care_undone": "Soin non réalisé"}


def nurse_tabs(p: dict, m: dict | None = None) -> dict:
    m = m or p["member"]
    if m.get("level") == "responsable" or m.get("roles") != ["infirmier"]:
        return {t: True for t in NURSE_TABS}
    return {t: (m.get("nurse_tabs") or {}).get(t, True) is not False for t in NURSE_TABS}


def _need(p: dict, *tabs: str) -> None:
    t = nurse_tabs(p)
    if not any(t[x] for x in tabs):
        raise HTTPException(403, "Accès coupé par le responsable de l'infirmerie.")


def _tz(p: dict) -> ZoneInfo:
    return ZoneInfo(p["clinic"].get("timezone") or "Africa/Conakry")


def _bounds(p: dict, day: str) -> tuple[str, str]:
    start = datetime.fromisoformat(day).replace(tzinfo=_tz(p))
    return start.astimezone(timezone.utc).isoformat(), (start + timedelta(days=1)).astimezone(timezone.utc).isoformat()


def _hm(p: dict, iso: str | None) -> str:
    return datetime.fromisoformat(iso).astimezone(_tz(p)).strftime("%H h %M") if iso else ""


def _mins(hm: str) -> int:
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


async def _journal(p: dict, day: str, user_ids: list[str] | None = None) -> list[dict]:
    a, b = _bounds(p, day)
    q = {"at": {"$gte": a, "$lt": b}, "action": {"$in": list(JOURNAL)}}
    if user_ids is not None:
        q["user_id"] = {"$in": user_ids}
    rows = await p["repo"].find("clinic_audit", q, {"action": 1, "target": 1, "user_id": 1, "user_name": 1, "at": 1}).sort("at", -1).to_list(1000)
    tns = {m.group(1) for x in rows if (m := TN.search(x.get("target") or ""))}
    names = {v["tracking_number"]: v.get("patient_name") for v in await p["repo"].find("clinic_visits", {"tracking_number": {"$in": list(tns)}}, {"tracking_number": 1, "patient_name": 1}).to_list(1000)}
    out, seen = [], set()
    for x in rows:
        t = x.get("target") or ""
        m, named = TN.search(t), re.match(r"(.+?) · n° ", t)
        tn = m.group(1) if m else None
        kind = JOURNAL[x["action"]] or ("care_undone" if "non fait" in t else "care_done")
        key = (tn, kind, t)
        if kind == "care_undone" and key in seen:
            continue  # un seul « Soin non réalisé » par soin
        seen.add(key)
        out.append({"at": x["at"], "hm": _hm(p, x["at"]), "user_id": x.get("user_id"), "user_name": x.get("user_name"), "tracking_number": tn,
                    "patient_name": names.get(tn) or (named.group(1) if named else None), "kind": kind, "label": JLABEL[kind]})
    return [x for x in out if x["patient_name"] and (not x["tracking_number"] or x["tracking_number"] in names)]


def _page(rows: list, offset: int, limit: int) -> dict:
    return {"items": rows[offset:offset + limit], "total": len(rows)}


JCOLS = ("hm", "user_name", "patient_name", "tracking_number", "label", "kind")


async def _messages(p: dict) -> list[dict]:
    notes = await db.notifications.find({"user_id": p["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(60)
    tns = {m.group(1) for n in notes if (m := TN.search(n.get("body") or ""))}
    vis = {v["tracking_number"]: v for v in await p["repo"].find("clinic_visits", {"tracking_number": {"$in": list(tns)}},
                                                                   {"id": 1, "tracking_number": 1, "patient_name": 1, "doctor_name": 1}).to_list(500)}
    soins: dict[str, list] = {}
    for r in await p["repo"].find("clinic_requests", {"service": "soins", "visit_id": {"$in": [v["id"] for v in vis.values()]}},
                                  {"id": 1, "visit_id": 1, "lines": 1, "created_at": 1}).to_list(500):
        soins.setdefault(r["visit_id"], []).append(r)
    out = []
    for n in notes:
        body = n.get("body") or ""
        m = TN.search(body)
        v = vis.get(m.group(1)) if m else None
        lines = []
        if "à préparer" in body:
            cat, title, author, text = "prep", "Patient à préparer", "Accueil", "Ce patient a été envoyé par l'accueil pour la prise des constantes."
        elif n.get("title") == "Nouvelle demande":
            if not v:
                continue  # visite disparue : pas de ligne sans nom de patient
            cat, title, author = "soins", "Nouveau soin prescrit", (v or {}).get("doctor_name") or "Médecin"
            text = "Un soin a été prescrit pour ce patient. Consultez le protocole validé avant sa réalisation."
            rs = soins.get((v or {}).get("id"), [])
            if rs:
                lines = decrypt_json(max([r for r in rs if r["created_at"] <= n["created_at"]] or rs, key=lambda r: r["created_at"])["lines"]) or []
        else:
            cat, title, author, text = "autre", n.get("title") if n.get("title") not in (None, "DocSoins Clinique") else "Information", "DocSoins Clinique", body
        times = sorted({t for li in lines for t in li.get("times") or []})
        out.append({"id": n["id"], "read": n.get("read", False), "created_at": n["created_at"], "hm": _hm(p, n["created_at"]), "category": cat, "title": title,
                    "author": author, "text": text, "patient_name": (v or {}).get("patient_name"), "tracking_number": m.group(1) if m else None,
                    "visit_id": (v or {}).get("id"), "protocol": ", ".join(li["name"] for li in lines) or None,
                    "scheduled": ", ".join(f"{t[:2]} h {t[3:]}" for t in times) or None, "recipient": "Infirmerie" if cat != "autre" else None})
    return out


@router.get("/nursing/room")
async def nursing_room(p: dict = Depends(clinic_access("care_tasks", "r"))):
    """Salle de soins : une ligne par patient à préparer et une ligne par soin, sans aucun montant."""
    from routers.clinic_visits import _local, _today, _yday
    from bson import ObjectId
    _need(p, "salle", "patients")
    today = _today(p)
    a, b = _bounds(p, today)
    now = _mins(_local(p).strftime("%H:%M"))
    prep = await p["repo"].find("clinic_visits", {"date": {"$in": [today, _yday(p)]}, "status": "arrive", "sent_to_nurse_at": {"$exists": True}, "kind": {"$ne": "labo_externe"}}).to_list(300)
    reqs = await p["repo"].find("clinic_requests", {"service": "soins", "status": {"$in": ["recue", "en_cours", "partielle"]}}).sort("created_at", 1).to_list(300)
    done_reqs = await p["repo"].find("clinic_requests", {"service": "soins", "doses.at": {"$gte": a, "$lt": b}}, {"doses": 1}).to_list(500)
    doses_today = [d for r in done_reqs for d in r.get("doses", []) if a <= d["at"] < b]
    day_vids = [v["id"] for v in await p["repo"].find("clinic_visits", {"date": today}, {"id": 1}).to_list(1000)]
    vitals_today = await p["repo"].count("clinic_vitals", {"at": {"$gte": a, "$lt": b}, "visit_id": {"$in": day_vids}})
    vids = {v["id"] for v in prep} | {r["visit_id"] for r in reqs}
    visits = {v["id"]: v for v in await p["repo"].find("clinic_visits", {"id": {"$in": list(vids)}}).to_list(500)}
    pats = {str(u["_id"]): u for u in await db.users.find({"_id": {"$in": [ObjectId(v["patient_id"]) for v in visits.values() if ObjectId.is_valid(v["patient_id"])]}},
                                                         {"sex": 1, "birth_date": 1}).to_list(500)}
    allergies: dict[str, list] = {}

    async def base(v):
        u = pats.get(v["patient_id"], {})
        y = (u.get("birth_date") or "")[:4]
        if v["patient_id"] not in allergies:
            allergies[v["patient_id"]] = (await _allergies(v["patient_id"]))[0] if v["patient_id"] else []
        return {"visit_id": v["id"], "patient_name": title_name(v.get("patient_name")), "tracking_number": v.get("tracking_number"), "sex": u.get("sex"),
                "age": int(today[:4]) - int(y) if y.isdigit() else None, "doctor_name": v.get("doctor_name"), "allergies": allergies[v["patient_id"]]}
    items = [{**await base(v), "key": f"prep-{v['id']}", "kind": "prep", "arrived": _hm(p, v["sent_to_nurse_at"]), "sent_at": v["sent_to_nurse_at"], "motif": v.get("motif") or ""}
             for v in sorted(prep, key=lambda v: v["sent_to_nurse_at"])]
    care = []
    for r in reqs:
        v = visits.get(r["visit_id"])
        if not v:
            continue
        marked = {(d["line_id"], d["time"]) for d in r.get("doses", [])}
        note = decrypt_json(r.get("note")) or ""
        for li in decrypt_json(r["lines"]) or []:
            for t in li.get("times") or ["unique"]:
                if (li["id"], t) in marked:
                    continue
                care.append({**await base(v), "key": f"{r['id']}-{li['id']}-{t}", "kind": "care", "request_id": r["id"], "line_id": li["id"], "time": t,
                             "name": li["name"], "state": "planifie" if t != "unique" and _mins(t) > now + 60 else "a_realiser",
                             "protocol": {**{k: li.get(k) for k in ("product", "dose", "route", "duration", "instructions")}, "times": li.get("times") or [], "note": note}})
    care.sort(key=lambda x: "00:00" if x["time"] == "unique" else x["time"])
    tabs = nurse_tabs(p)
    msgs = await _messages(p) if tabs["messages"] else []
    return {"items": items + care, "undone_reasons": UNDONE_REASONS, "tabs": tabs, "activity_total": len(await _journal(p, today)),
            "counts": {"to_prepare": len(items), "care_todo": len(care), "undone": sum(1 for d in doses_today if d["status"] == "non_fait"),
                       "done_today": sum(1 for d in doses_today if d["status"] == "fait")},
            "unread": sum(1 for m in msgs if not m["read"]),
            "transmissions": [m for m in msgs if not m["read"] and m["category"] == "soins"][:3]}


@router.get("/nursing/activity")
async def nursing_activity(offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access("care_tasks", "r"))):
    from routers.clinic_visits import _today
    _need(p, "salle")
    rows = [{"text": f"{j['label']} — {title_name(j['patient_name'])}", "hm": j["hm"]} for j in await _journal(p, _today(p))]
    return _page(rows, offset, limit)


@router.get("/nursing/history")
async def nursing_history(day: str = Query(pattern=DAY), p: dict = Depends(clinic_access("care_tasks", "r"))):
    _need(p, "salle")
    return {"day": day, "items": [{k: j[k] for k in JCOLS} for j in await _journal(p, day)]}


@router.post("/nursing/visits/{vid}/start")
async def nursing_start(vid: str, p: dict = Depends(clinic_access("care_tasks", "w"))):
    _need(p, "salle")
    v = await p["repo"].find_one("clinic_visits", {"id": vid}, {"patient_name": 1, "tracking_number": 1})
    if not v:
        raise HTTPException(404, "Visite introuvable.")
    target = f"{v.get('patient_name')} · n° {v.get('tracking_number')}"
    if not await p["repo"].find_one("clinic_audit", {"action": "Préparation commencée", "target": target}, {"id": 1}):
        await audit(p["clinic_id"], p["user"], p["roles"], "Préparation commencée", target)
    return {"ok": True}


@router.get("/nursing/messages")
async def nursing_messages(p: dict = Depends(clinic_access("care_tasks", "r"))):
    _need(p, "messages")
    items = await _messages(p)
    return {"items": items, "unread": sum(1 for m in items if not m["read"])}


@router.post("/nursing/messages/{nid}/read")
async def nursing_message_read(nid: str, p: dict = Depends(clinic_access("care_tasks", "r"))):
    _need(p, "messages")
    await db.notifications.update_one({"id": nid, "user_id": p["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


def _head_nurse(p: dict) -> None:
    if p["member"].get("level") != "responsable" or service_of(p["member"]) != "infirmerie":
        raise HTTPException(403, "Réservé au responsable de l'infirmerie.")


async def _team(p: dict) -> list[dict]:
    return [x for x in await p["repo"].find("clinic_members", None, {"signature_png": 0}).sort("name", 1).to_list(500) if service_of(x) == "infirmerie"]


@router.get("/nursing/team/journal")
async def nursing_team_journal(day: str = Query(pattern=DAY), member: str | None = None, kind: str | None = None, q: str = "",
                               offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access())):
    _head_nurse(p)
    team = await _team(p)
    uid = next((x["user_id"] for x in team if x["id"] == member), None)
    s = q.strip().lower()
    j = [x for x in await _journal(p, day, [x["user_id"] for x in team]) if (not member or x["user_id"] == uid) and (not kind or x["kind"] == kind)
         and (not s or s in x["patient_name"].lower() or s in (x["tracking_number"] or ""))]
    return _page([{k: x[k] for k in JCOLS} for x in j], offset, limit)


@router.get("/nursing/team")
async def nursing_team(p: dict = Depends(clinic_access())):
    from routers.clinic_visits import _today
    _head_nurse(p)
    team = await _team(p)
    jt = await _journal(p, _today(p), [x["user_id"] for x in team])
    per = Counter(j["user_id"] for j in jt)
    return {"label": "Infirmerie", "seats": {"used": (await seats_used(p["clinic_id"]))["infirmerie"], "limit": (await seats_of(p["clinic"]))["infirmerie"]},
            "members": [{**{k: x.get(k) for k in ("id", "name", "function", "level", "status", "nurse_tabs_by", "nurse_tabs_at")},
                         "self": x["user_id"] == p["user_id"], "today": per.get(x["user_id"], 0), "tabs": nurse_tabs(p, x)} for x in team],
            "actions_today": len(jt), "kinds": JLABEL, "tab_labels": NURSE_TABS}


class TabsIn(BaseModel):
    salle: bool
    patients: bool
    messages: bool


@router.put("/nursing/team/{mid}/tabs")
async def nursing_team_tabs(mid: str, body: TabsIn, p: dict = Depends(clinic_access())):
    _head_nurse(p)
    m = await p["repo"].find_one("clinic_members", {"id": mid}, {"signature_png": 0})
    if not m or service_of(m) != "infirmerie":
        raise HTTPException(404, "Membre introuvable dans l'infirmerie.")
    if m["user_id"] == p["user_id"] or m.get("level") == "responsable" or m.get("roles") != ["infirmier"]:
        raise HTTPException(403, "Rôle et habilitations supérieures : gérés par la direction.")
    d, at = body.model_dump(), _now()
    await db.clinic_members.update_one({"clinic_id": p["clinic_id"], "id": mid}, {"$set": {"nurse_tabs": d, "nurse_tabs_by": p["user"].get("name"), "nurse_tabs_at": at}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Accès d'un agent modifiés",
                f"{m.get('name')} : " + ", ".join(f"{NURSE_TABS[k]} {'activé' if v else 'coupé'}" for k, v in d.items()))
    return {"tabs": d, "nurse_tabs_by": p["user"].get("name"), "nurse_tabs_at": at}


@router.get("/nursing/patients")
async def nursing_patients(p: dict = Depends(clinic_access("care_tasks", "r"))):
    """File « Patients à préparer » : seulement les patients envoyés par l'accueil, plus anciens en premier."""
    from routers.clinic_visits import _today, _yday
    _need(p, "salle")
    vs = await p["repo"].find("clinic_visits", {"date": {"$in": [_today(p), _yday(p)]}, "status": "arrive", "sent_to_nurse_at": {"$exists": True}, "kind": {"$ne": "labo_externe"}}).to_list(300)
    vs.sort(key=lambda v: v["sent_to_nurse_at"])
    return {"items": [{"id": v["id"], "patient_name": title_name(v.get("patient_name")), "tracking_number": v.get("tracking_number"), "status": v["status"],
                       "doctor_name": v.get("doctor_name"), "sent_at": v["sent_to_nurse_at"], "motif": v.get("motif") or "", "vitals_done": False} for v in vs]}


class VitalsIn(BaseModel):
    values: dict[str, str]


@router.post("/nursing/visits/{vid}/vitals")
async def nursing_vitals(vid: str, body: VitalsIn, p: dict = Depends(clinic_access("care_tasks", "w"))):
    from routers.clinic_visits import StatusIn, change_status
    _need(p, "salle")
    v = await p["repo"].find_one("clinic_visits", {"id": vid})
    if not v:
        raise HTTPException(404, "Visite introuvable.")
    vals = {k: str(x)[:20] for k, x in body.values.items() if k in ("ta", "temp", "pouls", "spo2", "poids", "taille", "glyc") and str(x).strip()}
    w, h = _num(vals.get("poids")), _num(vals.get("taille"))
    if w and h:
        vals["imc"] = f"{w / ((h / 100 if h > 3 else h) ** 2):.1f}"
    alerts = vital_alerts(vals, vital_thresholds(p["clinic"]))
    flags = [a["label"] for a in alerts]
    motif = str(body.values.get("motif") or "").strip()[:300]
    await p["repo"].insert("clinic_vitals", {"visit_id": vid, "values": encrypt_json(vals), "flags": flags, "alerts": alerts, **_who(p)})
    if motif:
        await p["repo"].update("clinic_visits", {"id": vid}, {"$set": {"motif": motif}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Constantes saisies", f"{v.get('patient_name')} · n° {v.get('tracking_number')}")
    if v["status"] == "arrive":
        await change_status(vid, StatusIn(status="prepare"), p)
    await _notify([v.get("doctor_user_id")], "DocSoins Clinique",
                  f"Patient n° {v.get('tracking_number')} prêt, constantes prises" + (" (valeur à vérifier)" if alerts else ""))
    return {"values": vals, "flags": flags, "alerts": alerts}


def _care_out(r: dict, vitals: dict | None) -> dict:
    out = _base(r)
    out["doses"] = r.get("doses", [])
    out["vitals"] = vitals and {"values": decrypt_json(vitals["values"]), "by_name": vitals["by_name"], "at": vitals["at"], "flags": vitals.get("flags", [])}
    return out


@router.get("/nursing/requests")
async def nursing_requests(p: dict = Depends(clinic_access("care_tasks", "r"))):
    _need(p, "salle")
    rows = await p["repo"].find("clinic_requests", {"service": "soins", "status": {"$ne": "annulee"}}).sort("created_at", -1).to_list(300)
    out = []
    for r in rows:
        vit = await db.clinic_vitals.find_one({"clinic_id": p["clinic_id"], "visit_id": r["visit_id"]}, sort=[("at", -1)])
        out.append(_care_out(r, vit))
    return {"items": out, "undone_reasons": UNDONE_REASONS}


class DoseIn(BaseModel):
    line_id: str
    time: str = Field(pattern=r"^\d{2}:\d{2}$|^unique$")
    status: str = Field(pattern="^(fait|non_fait)$")
    reason: str | None = None


@router.post("/nursing/requests/{rid}/doses")
async def nursing_dose(rid: str, body: DoseIn, p: dict = Depends(clinic_access("care_tasks", "w"))):
    _need(p, "salle")
    r = await _request(p, rid)
    if r["service"] != "soins" or r["status"] in ("annulee", "faite", "non_faite"):
        raise HTTPException(409, "Ce soin n'est plus à faire.")
    if body.status == "non_fait" and body.reason not in UNDONE_REASONS:
        raise HTTPException(400, "Motif obligatoire pour un soin non fait.")
    lines = decrypt_json(r["lines"]) or []
    line = next((li for li in lines if li["id"] == body.line_id), None)
    if not line:
        raise HTTPException(404, "Soin introuvable.")
    doses = [d for d in r.get("doses", []) if not (d["line_id"] == body.line_id and d["time"] == body.time)]
    doses.append({"line_id": body.line_id, "time": body.time, "status": body.status, "reason": body.reason, **_who(p)})
    expected = {(li["id"], t) for li in lines for t in (li.get("times") or ["unique"])}
    marked = {(d["line_id"], d["time"]): d["status"] for d in doses}
    status = "en_cours"
    if expected <= set(marked):
        status = "non_faite" if all(s == "non_fait" for s in marked.values()) else "faite"
    new = await _set_status(p, r, status, {"doses": doses})
    await audit(p["clinic_id"], p["user"], p["roles"], "Prise visée", f"{r.get('patient_name')} · n° {r.get('tracking_number')} · {body.time} · {'fait' if body.status == 'fait' else 'non fait'}")
    if body.status == "non_fait":
        await _alert(p, r, f"Soin non fait pour le patient {r.get('tracking_number')}")
    else:
        await _notify([r.get("doctor_user_id")], "DocSoins Clinique", f"Soin réalisé pour le patient {r.get('tracking_number')}")
    return _care_out(new, None)


# ---------- Pharmacie ----------

def _qty(li: dict) -> int:
    m = re.match(r"\s*(\d+)", str(li.get("quantity") or ""))
    return int(m.group(1)) if m else 1


def _pharma_out(r: dict, allergies: list, no_allergy: bool) -> dict:
    out = _base(r)
    disp = r.get("dispensing", {})
    lines, total, given = [], 0, 0
    for li in out["lines"]:
        d = disp.get(li["id"], {})
        q = _qty(li)
        g = min(d.get("delivered", 0), q)
        total += q
        given += g
        lines.append({**li, "prescribed": q, "delivered": g, "remaining": q - g, "state": d.get("state", "a_traiter"), "reason": d.get("reason"),
                      "precision": d.get("precision"), "equivalent": d.get("equivalent"), "equivalent_approved": d.get("equivalent_approved", False), "at": d.get("at"),
                      "proposal": proposal_out(d.get("proposal"))})
    out.update({"lines": lines, "prescribed": total, "delivered": given, "remaining": total - given,
                "progress": round(100 * given / total) if total else 0, "allergies": allergies, "no_known_allergy": no_allergy,
                "prescription_code": r.get("prescription_code"), "visa_name": r.get("pharma_visa_name"), "visa_at": r.get("pharma_visa_at")})
    out["missing"] = sum(li["state"] == "indisponible" for li in lines)
    out["state"] = _pharma_state(r, out["missing"])
    return out


def _pharma_state(r: dict, missing: int) -> str:
    """Règle unique (liste, détail, compteurs) : todo, partial, missing (délivrée · n non délivré), none, delivered."""
    s = r["status"]
    return "partial" if s == "partielle" else "none" if s == "non_faite" else ("missing" if missing else "delivered") if s == "delivree" else "todo"


def _tab(r: dict) -> str:
    return "closed" if r["status"] in ("delivree", "non_faite", "annulee") else "partial" if r["status"] == "partielle" else "todo"


@router.get("/pharmacy/requests")
async def pharmacy_list(tab: str = Query("tout", pattern="^(tout|todo|partial|signal|closed|none)$"), offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50),
                        p: dict = Depends(clinic_access("dispensing", "r"))):
    """Accueil de la pharmacie : 4 compteurs, filtres, une ligne par ordonnance, sans aucun montant."""
    from routers.clinic_visits import _today
    _ph_need(p, "ordonnances")
    today = _today(p)
    rows = await p["repo"].find("clinic_requests", {"service": "pharmacie", "status": {"$ne": "annulee"}}).sort("created_at", -1).to_list(1000)
    done_today = lambda r: _tab(r) == "closed" and (r.get("pharma_visa_at") or "") >= today  # noqa: E731
    flagged = lambda r: any(d.get("state") == "indisponible" for d in (r.get("dispensing") or {}).values()) and (_tab(r) != "closed" or done_today(r))  # noqa: E731
    counts = {"todo": sum(_tab(r) == "todo" for r in rows), "partial": sum(_tab(r) == "partial" for r in rows),
              "signal": sum(flagged(r) for r in rows), "closed": sum(done_today(r) and r["status"] != "non_faite" for r in rows),
              "none": sum(done_today(r) and r["status"] == "non_faite" for r in rows)}
    sel = [r for r in rows if (tab == "tout" and (_tab(r) != "closed" or done_today(r))) or (tab == "closed" and done_today(r) and r["status"] != "non_faite")
           or (tab == "none" and done_today(r) and r["status"] == "non_faite") or (tab in ("todo", "partial") and _tab(r) == tab)
           or (tab == "signal" and flagged(r))]
    sel.sort(key=lambda r: ({"todo": 0, "partial": 1, "closed": 2}[_tab(r)], r["created_at"]))
    page = sel[offset:offset + limit]
    items = []
    for r in page:
        a, none = await _allergies(r["patient_id"])
        items.append(_pharma_out(r, a, none))
    items = await _enrich(p, items, page)
    return {"items": items, "total": len(sel), "counts": counts, "tabs": {"todo": counts["todo"], "partial": counts["partial"], "signal": counts["signal"], "closed": counts["closed"], "none": counts["none"]}}


@router.get("/pharmacy/requests/{rid}")
async def pharmacy_sheet(rid: str, p: dict = Depends(clinic_access("dispensing", "r"))):
    """Écran de délivrance : l'ordonnance signée destinée à la pharmacie (sans notes ni diagnostic) et les lignes à délivrer."""
    from routers.prescriptions import _decrypt
    _ph_need(p, "ordonnances")
    r = await _request(p, rid)
    if r["service"] != "pharmacie":
        raise HTTPException(403, "Accès refusé : cette demande n'est pas destinée à la pharmacie.")
    a, none = await _allergies(r["patient_id"])
    out = (await _enrich(p, [_pharma_out(r, a, none)], [r]))[0]
    doc = await db.prescriptions.find_one({"id": r.get("prescription_id"), "clinic_id": p["clinic_id"]}, {"_id": 0}) if r.get("prescription_id") else None
    if doc:
        rx = {**_decrypt(doc), "notes": "", "patient_birth_date": doc.get("patient_birth_date"), "clinic": doc.get("clinic_snapshot"),
              "doctor": doc.get("doctor_snapshot") or {"name": doc.get("doctor_name"), "specialty": "", "onmg_number": ""}}
        out.update(rx=rx, valid_until=rx["valid_until"], renewals=rx["renewals"], expired=bool(rx["valid_until"]) and rx["valid_until"] < _now())
    out["times_dispensed"] = sum(1 for h in r.get("history", []) if h.get("status") == "delivree")
    disp = r.get("dispensing") or {}
    out["log"] = sorted([{"name": li["name"], "state": li["state"], "by_name": disp.get(li["id"], {}).get("by_name"), "at": disp.get(li["id"], {}).get("at")}
                         for li in out["lines"] if li["state"] != "a_traiter"], key=lambda x: x["at"] or "")
    return out


class DispenseIn(BaseModel):
    action: str = Field(pattern="^(deliver|partial|unavailable|substitute)$")
    quantity: int | None = Field(default=None, ge=0, le=1000)
    reason: str | None = Field(default=None, max_length=300)
    precision: str | None = Field(default=None, max_length=200)
    equivalent: str | None = Field(default=None, max_length=200)
    seen_at: str | None = None
    allergy_reason: str | None = Field(default=None, max_length=300)
    expired_ok: bool = False


def _allergy_hit(name: str, allergies: list[str]) -> bool:
    a = " ".join(norm(x) for x in allergies)
    n = norm(name or "")
    peni = any(w in a for w in ("penicil", "amoxi", "beta-lact"))
    return bool(n) and ((peni and any(w in n for w in ("amoxi", "penicil", "ampici", "augmentin", "oxacil"))) or any(w in n for w in a.split() if len(w) > 4))


@router.post("/pharmacy/requests/{rid}/lines/{line_id}")
async def pharmacy_line(rid: str, line_id: str, body: DispenseIn, p: dict = Depends(clinic_access("dispensing", "w"))):
    r = await _request(p, rid)
    if r["service"] != "pharmacie" or _tab(r) == "closed":
        raise HTTPException(409, "Ordonnance clôturée.")
    li = next((x for x in decrypt_json(r["lines"]) or [] if x["id"] == line_id), None)
    if not li:
        raise HTTPException(404, "Ligne introuvable.")
    d = dict((r.get("dispensing") or {}).get(line_id, {}))
    prev_at = d.get("at") or None
    if prev_at != (body.seen_at or None):
        raise HTTPException(409, f"Déjà enregistré par {d.get('by_name') or 'un collègue'} : l'écran est mis à jour, vérifiez avant de délivrer.")
    if r.get("prescription_id") and not body.expired_ok:
        rx = await db.prescriptions.find_one({"id": r["prescription_id"]}, {"valid_until": 1})
        if rx and rx.get("valid_until") and rx["valid_until"] < _now():
            raise HTTPException(409, {"code": "EXPIRED", "message": "Ordonnance expirée : confirmez avant de délivrer."})
    q = _qty(li)
    qty = q if body.quantity is None else body.quantity
    if qty > q:
        raise HTTPException(400, f"La quantité délivrée ne peut pas dépasser le prescrit ({q}).")
    reason = (body.reason or "").strip()
    if body.action in ("unavailable", "substitute") and len(reason) < 3:
        raise HTTPException(400, "Motif obligatoire.")
    if body.action == "substitute" and (len((body.equivalent or "").strip()) < 2 or qty < 1):
        raise HTTPException(400, "Indiquez le médicament remis et sa quantité.")
    if body.action != "unavailable":
        a, _ = await _allergies(r["patient_id"])
        name = body.equivalent if body.action == "substitute" else li["name"]
        if _allergy_hit(name, a):
            if len((body.allergy_reason or "").strip()) < 3:
                raise HTTPException(409, {"code": "ALLERGY", "message": f"Allergie du patient ({', '.join(a)}) : {name} correspond. Indiquez un motif pour continuer."})
            d["allergy_reason"] = body.allergy_reason.strip()
    if li.get("off_list") and body.action != "unavailable" and not (body.precision or d.get("precision")):
        raise HTTPException(400, "Médicament hors liste : précisez le produit délivré.")
    if body.action == "unavailable":
        d.update(state="indisponible", reason=reason, delivered=0)
    elif body.action == "substitute":
        d.update(state="substitue", reason=reason, equivalent=body.equivalent.strip(), delivered=qty)
    elif qty == 0:
        raise HTTPException(400, "Quantité 0 : choisissez « Non délivré » avec un motif.")
    else:
        d.update(delivered=qty, state="delivre" if qty == q else "partiel")
    if body.precision:
        d["precision"] = body.precision
    d.update(by_name=p["user"].get("name"), at=_now())
    # Écriture conditionnelle : deux postes simultanés ne délivrent jamais deux fois la même ligne.
    claimed = await p["repo"].update("clinic_requests", {"id": rid, f"dispensing.{line_id}.at": prev_at or {"$exists": False}}, {"$set": {f"dispensing.{line_id}": d}})
    if not claimed:
        raise HTTPException(409, "Déjà enregistré par un collègue : l'écran est mis à jour, vérifiez avant de délivrer.")
    new = await _set_status(p, r, "en_cours" if r["status"] == "recue" else r["status"])
    await audit(p["clinic_id"], p["user"], p["roles"], "Délivrance enregistrée", f"n° {r.get('tracking_number')} · {d['state']}")
    if body.action in ("unavailable", "substitute"):
        what = f"{li['name']} remplacé par {d['equivalent']}" if body.action == "substitute" else f"{li['name']} non délivré"
        await _alert(p, r, f"Pharmacie, patient {r.get('tracking_number')} : {what}, motif : {reason}")
    a, none = await _allergies(r["patient_id"])
    return _pharma_out(new, a, none)


@router.post("/requests/{rid}/lines/{line_id}/approve-equivalent")
async def approve_equivalent(rid: str, line_id: str, p: dict = Depends(clinic_access("service_requests", "w"))):
    r = await _request(p, rid)
    if r["service"] != "pharmacie":
        raise HTTPException(404, "Demande introuvable.")
    await p["repo"].update("clinic_requests", {"id": rid}, {"$set": {f"dispensing.{line_id}.equivalent_approved": True}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Équivalent accepté", f"n° {r.get('tracking_number')}")
    return {"ok": True}


@router.post("/pharmacy/requests/{rid}/close")
async def pharmacy_close(rid: str, p: dict = Depends(clinic_access("dispensing", "w"))):
    r = await _request(p, rid)
    if r["service"] != "pharmacie" or _tab(r) == "closed":
        raise HTTPException(409, "Ordonnance déjà clôturée.")
    out = _pharma_out(r, [], False)
    if any(li["state"] == "a_traiter" for li in out["lines"]):
        raise HTTPException(409, "Traitez chaque ligne avant de confirmer la délivrance.")
    status = "partielle" if any(li["state"] == "partiel" for li in out["lines"]) else "non_faite" if all(li["state"] == "indisponible" for li in out["lines"]) else "delivree"
    new = await _set_status(p, r, status, {"pharma_visa_by": p["user_id"], "pharma_visa_name": p["user"].get("name"), "pharma_visa_at": _now()})
    if r.get("prescription_id"):
        await db.prescriptions.update_one({"id": r["prescription_id"]}, {"$set": {"status": "DISPENSED" if status == "delivree" else "PARTIAL", "dispensed_at": _now()}})
    if status == "partielle":
        await _alert(p, r, f"Délivrance partielle pour le patient {r.get('tracking_number')}")
        secs = await db.clinic_members.distinct("user_id", {"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": {"$in": ["secretaire", "administratrice"]}})
        await _notify(secs, "DocSoins Clinique", f"Délivrance partielle pour le patient {r.get('tracking_number')}")
    else:
        await _notify([r.get("doctor_user_id")], "DocSoins Clinique", f"Ordonnance délivrée pour le patient {r.get('tracking_number')}")
    a, none = await _allergies(r["patient_id"])
    return _pharma_out(new, a, none)


# ---------- Médecin : alertes ----------

@router.get("/alerts")
async def alerts(p: dict = Depends(clinic_access("service_requests", "r"))):
    rows = await p["repo"].find("clinic_alerts", {"doctor_user_id": p["user_id"], "read": False}).sort("at", -1).to_list(50)
    return {"items": rows}


@router.post("/alerts/{aid}/read")
async def alert_read(aid: str, p: dict = Depends(clinic_access("service_requests", "r"))):
    await p["repo"].update("clinic_alerts", {"id": aid, "doctor_user_id": p["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


# ---------- Coque du laboratoire : menu, messages, équipe, patients ----------

LAB_ACTIONS = {"Résultat validé": "validate", "Résultat corrigé": "correct", "Brouillon de résultat": "draft", "Résultat importé": "import",
               "Résultat importé remplacé": "import", "Statut de demande modifié": "status", "Accès d'un agent modifiés": None}
LAB_KINDS = {"sample": "Échantillon reçu", "submit": "Envoyé à validation", "validate": "Validé", "correct": "Corrigé", "undone": "Non réalisée",
             "draft": "Brouillon", "import": "Import"}


async def _lab_team(p: dict) -> list[dict]:
    return [x for x in await p["repo"].find("clinic_members", None, {"signature_png": 0}).sort("name", 1).to_list(500) if service_of(x) == "laboratoire"]


@router.get("/lab/me")
async def lab_me(p: dict = Depends(clinic_access("lab_requests", "r"))):
    head = p["member"].get("level") == "responsable" and service_of(p["member"]) == "laboratoire"
    msgs = await _lab_messages(p) if lab_tabs(p)["messages"] else []
    todo = len(await p["repo"].find("clinic_requests", {"service": "labo", "status": {"$in": ["recue", "en_cours", "partielle", "a_valider"]}}, {"id": 1}).to_list(1000))
    return {"tabs": lab_tabs(p), "head": head, "can_validate": bool((await _member(p)).get("can_validate_lab")), "unread": sum(1 for m in msgs if not m["read"]), "todo": todo}


async def _lab_messages(p: dict) -> list[dict]:
    notes = await db.notifications.find({"user_id": p["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(60)
    tns = list({m.group(1) for n in notes if (m := TN.search(n.get("body") or ""))})
    reqs = await p["repo"].find("clinic_requests", {"service": "labo", "tracking_number": {"$in": tns}}, {"id": 1, "tracking_number": 1, "patient_name": 1, "exam_number": 1, "created_at": 1}).to_list(500)
    out = []
    for n in notes:
        body, title = n.get("body") or "", n.get("title") or ""
        m = TN.search(body)
        rs = sorted([r for r in reqs if m and r["tracking_number"] == m.group(1)], key=lambda r: r["created_at"])
        r = next((x for x in reversed(rs) if x["created_at"] <= n["created_at"]), rs[-1] if rs else None)
        cat = "validation" if title == "Résultat à valider" else "saisir" if title in ("Nouvelle demande", "Demande urgente") else "autre"
        text = {"validation": "Des résultats ont été saisis : ils attendent la validation du responsable.",
                "saisir": "Une analyse a été demandée par le médecin. Elle s'affiche dans Analyses."}.get(cat, body)
        out.append({"id": n["id"], "read": n.get("read", False), "hm": _hm(p, n["created_at"]), "category": cat, "urgent": title == "Demande urgente",
                    "title": "Demande urgente" if title == "Demande urgente" else "Nouvelle demande d'analyse" if cat == "saisir" else title if title not in ("", "DocSoins Clinique") else "Information",
                    "author": "DocSoins Clinique", "text": text, "patient_name": (r or {}).get("patient_name"), "exam_number": (r or {}).get("exam_number"), "request_id": (r or {}).get("id")})
    return out


@router.get("/lab/messages")
async def lab_messages(p: dict = Depends(clinic_access("lab_requests", "r"))):
    _lab_need(p, "messages")
    items = await _lab_messages(p)
    return {"items": items, "unread": sum(1 for m in items if not m["read"])}


@router.post("/lab/messages/{nid}/read")
async def lab_message_read(nid: str, p: dict = Depends(clinic_access("lab_requests", "r"))):
    """Marque la notification comme lue ; ne valide aucun résultat."""
    _lab_need(p, "messages")
    await db.notifications.update_one({"id": nid, "user_id": p["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


async def _lab_journal(p: dict, day: str, uids: list[str]) -> list[dict]:
    a, b = _bounds(p, day)
    rows = await p["repo"].find("clinic_audit", {"at": {"$gte": a, "$lt": b}, "user_id": {"$in": uids}, "action": {"$in": [k for k, v in LAB_ACTIONS.items() if v]}}).sort("at", -1).to_list(1000)
    tns = {m.group(1) for x in rows if (m := TN.search(x.get("target") or ""))}
    names = {v["tracking_number"]: v.get("patient_name") for v in await p["repo"].find("clinic_visits", {"tracking_number": {"$in": list(tns)}}, {"tracking_number": 1, "patient_name": 1}).to_list(1000)}
    out = []
    for x in rows:
        t, k = x.get("target") or "", LAB_ACTIONS[x["action"]]
        if k == "status":
            k = "sample" if t.endswith("En cours") else "submit" if t.endswith("À valider") else "undone" if t.endswith(("Non faite", "Non réalisé")) else None
        if not k:
            continue
        m = TN.search(t)
        out.append({"hm": _hm(p, x["at"]), "user_id": x.get("user_id"), "user_name": x.get("user_name"), "tracking_number": m.group(1) if m else None,
                    "patient_name": names.get(m.group(1)) if m else None, "kind": k, "label": LAB_KINDS[k]})
    return out


@router.get("/lab/team")
async def lab_team(p: dict = Depends(clinic_access())):
    from routers.clinic_visits import _today
    _head_lab(p)
    team = await _lab_team(p)
    jt = await _lab_journal(p, _today(p), [x["user_id"] for x in team])
    per = Counter(j["user_id"] for j in jt)
    return {"label": "Laboratoire", "seats": {"used": (await seats_used(p["clinic_id"]))["laboratoire"], "limit": (await seats_of(p["clinic"]))["laboratoire"]},
            "members": [{**{k: x.get(k) for k in ("id", "name", "function", "level", "status")}, "nurse_tabs_by": x.get("lab_tabs_by"), "nurse_tabs_at": x.get("lab_tabs_at"),
                         "self": x["user_id"] == p["user_id"], "today": per.get(x["user_id"], 0), "tabs": lab_tabs(p, x)} for x in team],
            "actions_today": len(jt), "kinds": LAB_KINDS, "tab_labels": LAB_TABS}


@router.get("/lab/team/journal")
async def lab_team_journal(day: str = Query(pattern=DAY), member: str | None = None, kind: str | None = None, q: str = "",
                           offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access())):
    _head_lab(p)
    team = await _lab_team(p)
    uid = next((x["user_id"] for x in team if x["id"] == member), None)
    s = q.strip().lower()
    j = [x for x in await _lab_journal(p, day, [x["user_id"] for x in team]) if (not member or x["user_id"] == uid) and (not kind or x["kind"] == kind)
         and (not s or s in (x["patient_name"] or "").lower() or s in (x["tracking_number"] or ""))]
    return _page(j, offset, limit)


class LabTabsIn(BaseModel):
    analyses: bool
    patients: bool
    messages: bool


@router.put("/lab/team/{mid}/tabs")
async def lab_team_tabs(mid: str, body: LabTabsIn, p: dict = Depends(clinic_access())):
    _head_lab(p)
    m = await p["repo"].find_one("clinic_members", {"id": mid}, {"signature_png": 0})
    if not m or service_of(m) != "laboratoire":
        raise HTTPException(404, "Membre introuvable dans le laboratoire.")
    if m["user_id"] == p["user_id"] or m.get("level") == "responsable" or m.get("roles") != ["laboratoire"]:
        raise HTTPException(403, "Rôle et habilitations supérieures : gérés par la direction.")
    d, at = body.model_dump(), _now()
    await db.clinic_members.update_one({"clinic_id": p["clinic_id"], "id": mid}, {"$set": {"lab_tabs": d, "lab_tabs_by": p["user"].get("name"), "lab_tabs_at": at}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Accès d'un agent modifiés", f"{m.get('name')} : " + ", ".join(f"{LAB_TABS[k]} {'activé' if v else 'coupé'}" for k, v in d.items()))
    return {"tabs": d, "nurse_tabs_by": p["user"].get("name"), "nurse_tabs_at": at}


@router.get("/lab/patients")
async def lab_patients(p: dict = Depends(clinic_access("lab_requests", "r"))):
    """Patients ayant une demande d'analyse, en lecture : identité, demandes, résultats, renseignement et consigne. Jamais diagnostic, antécédents ni ordonnance."""
    _lab_need(p, "patients")
    rows = await p["repo"].find("clinic_requests", {"service": "labo", "status": {"$ne": "annulee"}}).sort("created_at", -1).to_list(500)
    items = await _enrich(p, [_lab_out(p, r) for r in rows], rows)
    by: dict[str, dict] = {}
    for o, r in zip(items, rows):
        pt = by.setdefault(r.get("patient_id"), {"patient_id": r.get("patient_id"), "patient_name": o["patient_name"], **o["patient"], "requests": []})
        last = o["result_versions"][-1] if o["result_versions"] else None
        pt["requests"].append({k: o.get(k) for k in ("id", "exam_number", "status", "status_label", "created_at", "clinical_info", "note", "undone_reason", "priority")}
                              | {"lines": [li["name"] for li in o["lines"]], "rows": last["rows"] if last else [], "corrected": bool(last and last.get("corrected"))})
    return {"items": list(by.values())}



# ---------- Coque de la pharmacie : menu, messages, équipe, patients (aucun montant ni stock) ----------

PHARMA_TABS = {"ordonnances": "Ordonnances", "patients": "Patients", "messages": "Messages"}
PH_KINDS = {"deliver": "Délivré", "partial": "En partie", "substitute": "Substitué", "unavailable": "Non délivré", "close": "Délivrance confirmée"}
PH_STATE_KIND = {"delivre": "deliver", "partiel": "partial", "substitue": "substitute", "indisponible": "unavailable"}
PH_STATE_LABEL = {"todo": "À délivrer", "partial": "Délivrée en partie", "missing": "Délivrée", "none": "Non délivrée", "delivered": "Délivrée"}


def pharma_tabs(p: dict, m: dict | None = None) -> dict:
    """Responsable : tout. Agent : espaces activés par le responsable (Équipe jamais délégué)."""
    m = m or p["member"]
    if m.get("level") == "responsable" or m.get("roles") != ["pharmacie"]:
        return {t: True for t in PHARMA_TABS}
    return {t: (m.get("pharma_tabs") or {}).get(t, True) is not False for t in PHARMA_TABS}


def _ph_need(p: dict, tab: str) -> None:
    if not pharma_tabs(p)[tab]:
        raise HTTPException(403, "Accès coupé par le responsable de la pharmacie.")


def _head_ph(p: dict) -> None:
    if p["member"].get("level") != "responsable" or service_of(p["member"]) != "pharmacie":
        raise HTTPException(403, "Réservé au responsable de la pharmacie.")


async def _ph_team(p: dict) -> list[dict]:
    return [x for x in await p["repo"].find("clinic_members", None, {"signature_png": 0}).sort("name", 1).to_list(500) if service_of(x) == "pharmacie"]


@router.get("/pharmacy/me")
async def pharmacy_me(p: dict = Depends(clinic_access("dispensing", "r"))):
    head = p["member"].get("level") == "responsable" and service_of(p["member"]) == "pharmacie"
    todo = len(await p["repo"].find("clinic_requests", {"service": "pharmacie", "status": {"$in": ["recue", "en_cours", "partielle"]}}, {"id": 1}).to_list(1000))
    return {"tabs": pharma_tabs(p), "head": head, "todo": todo}


async def _ph_messages(p: dict) -> list[dict]:
    notes = await db.notifications.find({"user_id": p["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(60)
    tns = list({m.group(1) for n in notes if (m := TN.search(n.get("body") or ""))})
    reqs = await p["repo"].find("clinic_requests", {"service": "pharmacie", "tracking_number": {"$in": tns}}, {"id": 1, "tracking_number": 1, "patient_name": 1, "created_at": 1}).to_list(500)
    out = []
    for n in notes:
        m = TN.search(n.get("body") or "")
        rs = sorted([r for r in reqs if m and r["tracking_number"] == m.group(1)], key=lambda r: r["created_at"])
        r = next((x for x in reversed(rs) if x["created_at"] <= n["created_at"]), rs[-1] if rs else None)
        new = n.get("title") in ("Nouvelle demande", "Demande urgente")
        out.append({"id": n["id"], "read": n.get("read", False), "at": n["created_at"], "hm": _hm(p, n["created_at"]), "category": "delivrer" if new else "autre",
                    "title": "Nouvelle ordonnance à délivrer" if new else (n.get("title") if n.get("title") not in ("", "DocSoins Clinique") else "Information"),
                    "author": "DocSoins Clinique", "text": "Le médecin a envoyé une ordonnance. Elle s'affiche dans Ordonnances." if new else n.get("body") or "",
                    "patient_name": (r or {}).get("patient_name"), "tracking_number": (r or {}).get("tracking_number"), "request_id": (r or {}).get("id")})
    # Substitutions et non-délivrances signalées au médecin prescripteur (déjà lues : simple suivi).
    rows = await p["repo"].find("clinic_requests", {"service": "pharmacie", "status": {"$ne": "annulee"}}).sort("created_at", -1).to_list(200)
    for r in rows:
        names = {li["id"]: li["name"] for li in decrypt_json(r.get("lines")) or []}
        for lid, d in (r.get("dispensing") or {}).items():
            if d.get("state") in ("substitue", "indisponible") and d.get("at"):
                what = f"{names.get(lid)} remplacé par {d.get('equivalent')}" if d["state"] == "substitue" else f"{names.get(lid)} non délivré"
                out.append({"id": f"sig-{r['id']}-{lid}", "read": True, "at": d["at"], "hm": _hm(p, d["at"]), "category": "signal",
                            "title": "Substitution signalée au médecin" if d["state"] == "substitue" else "Non-délivrance signalée au médecin",
                            "author": d.get("by_name") or "Pharmacie", "text": f"{what}, motif : {d.get('reason')}", "patient_name": title_name(r.get("patient_name")),
                            "tracking_number": r.get("tracking_number"), "request_id": r["id"]})
    return sorted(out, key=lambda x: x["at"], reverse=True)[:80]


@router.get("/pharmacy/messages")
async def pharmacy_messages(p: dict = Depends(clinic_access("dispensing", "r"))):
    _ph_need(p, "messages")
    items = await _ph_messages(p)
    return {"items": items, "unread": sum(1 for m in items if not m["read"])}


@router.post("/pharmacy/messages/{nid}/read")
async def pharmacy_message_read(nid: str, p: dict = Depends(clinic_access("dispensing", "r"))):
    """Marque la notification comme lue ; ne délivre rien."""
    _ph_need(p, "messages")
    await db.notifications.update_one({"id": nid, "user_id": p["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


async def _ph_journal(p: dict, day: str, uids: list[str]) -> list[dict]:
    a, b = _bounds(p, day)
    rows = await p["repo"].find("clinic_audit", {"at": {"$gte": a, "$lt": b}, "user_id": {"$in": uids}, "action": {"$in": ["Délivrance enregistrée", "Statut de demande modifié"]}}).sort("at", -1).to_list(1000)
    tns = {m.group(1) for x in rows if (m := TN.search(x.get("target") or ""))}
    names = {v["tracking_number"]: v.get("patient_name") for v in await p["repo"].find("clinic_visits", {"tracking_number": {"$in": list(tns)}}, {"tracking_number": 1, "patient_name": 1}).to_list(1000)}
    out = []
    for x in rows:
        t = x.get("target") or ""
        k = PH_STATE_KIND.get(t.rsplit("· ", 1)[-1].strip()) if x["action"] == "Délivrance enregistrée" else "close" if t.endswith(("Délivrée", "Délivrée en partie", "Non faite", "Non réalisé")) else None
        if not k:
            continue
        m = TN.search(t)
        out.append({"hm": _hm(p, x["at"]), "user_id": x.get("user_id"), "user_name": x.get("user_name"), "tracking_number": m.group(1) if m else None,
                    "patient_name": names.get(m.group(1)) if m else None, "kind": k, "label": PH_KINDS[k]})
    return out


@router.get("/pharmacy/team")
async def pharmacy_team(p: dict = Depends(clinic_access())):
    from routers.clinic_visits import _today
    _head_ph(p)
    team = await _ph_team(p)
    jt = await _ph_journal(p, _today(p), [x["user_id"] for x in team])
    per = Counter(j["user_id"] for j in jt)
    return {"label": "Pharmacie", "seats": {"used": (await seats_used(p["clinic_id"]))["pharmacie"], "limit": (await seats_of(p["clinic"]))["pharmacie"]},
            "members": [{**{k: x.get(k) for k in ("id", "name", "function", "level", "status")}, "nurse_tabs_by": x.get("pharma_tabs_by"), "nurse_tabs_at": x.get("pharma_tabs_at"),
                         "self": x["user_id"] == p["user_id"], "today": per.get(x["user_id"], 0), "tabs": pharma_tabs(p, x)} for x in team],
            "actions_today": len(jt), "kinds": PH_KINDS, "tab_labels": PHARMA_TABS}


@router.get("/pharmacy/team/journal")
async def pharmacy_team_journal(day: str = Query(pattern=DAY), member: str | None = None, kind: str | None = None, q: str = "",
                                offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access())):
    _head_ph(p)
    team = await _ph_team(p)
    uid = next((x["user_id"] for x in team if x["id"] == member), None)
    s = q.strip().lower()
    j = [x for x in await _ph_journal(p, day, [x["user_id"] for x in team]) if (not member or x["user_id"] == uid) and (not kind or x["kind"] == kind)
         and (not s or s in (x["patient_name"] or "").lower() or s in (x["tracking_number"] or ""))]
    return _page(j, offset, limit)


class PharmaTabsIn(BaseModel):
    ordonnances: bool
    patients: bool
    messages: bool


@router.put("/pharmacy/team/{mid}/tabs")
async def pharmacy_team_tabs(mid: str, body: PharmaTabsIn, p: dict = Depends(clinic_access())):
    _head_ph(p)
    m = await p["repo"].find_one("clinic_members", {"id": mid}, {"signature_png": 0})
    if not m or service_of(m) != "pharmacie":
        raise HTTPException(404, "Membre introuvable dans la pharmacie.")
    if m["user_id"] == p["user_id"] or m.get("level") == "responsable" or m.get("roles") != ["pharmacie"]:
        raise HTTPException(403, "Rôle et habilitations supérieures : gérés par la direction.")
    d, at = body.model_dump(), _now()
    await db.clinic_members.update_one({"clinic_id": p["clinic_id"], "id": mid}, {"$set": {"pharma_tabs": d, "pharma_tabs_by": p["user"].get("name"), "pharma_tabs_at": at}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Accès d'un agent modifiés", f"{m.get('name')} : " + ", ".join(f"{PHARMA_TABS[k]} {'activé' if v else 'coupé'}" for k, v in d.items()))
    return {"tabs": d, "nurse_tabs_by": p["user"].get("name"), "nurse_tabs_at": at}


@router.get("/pharmacy/patients")
async def pharmacy_patients(p: dict = Depends(clinic_access("dispensing", "r"))):
    """Patients ayant une ordonnance destinée à la pharmacie : identité, dernière ordonnance et état. Jamais diagnostic ni notes."""
    _ph_need(p, "patients")
    rows = await p["repo"].find("clinic_requests", {"service": "pharmacie", "status": {"$ne": "annulee"}}).sort("created_at", -1).to_list(500)
    by: dict[str, dict] = {}
    for r in rows:
        if r.get("patient_id") in by:
            by[r["patient_id"]]["count"] += 1
            continue
        missing = sum(d.get("state") == "indisponible" for d in (r.get("dispensing") or {}).values())
        by[r.get("patient_id")] = {"patient_id": r.get("patient_id"), "patient_name": title_name(r.get("patient_name")), "request_id": r["id"], "last_at": r["created_at"],
                                   "state": _pharma_state(r, missing), "missing": missing, "count": 1, "_r": r}
    vals = list(by.values())
    await _enrich(p, vals, [v.pop("_r") for v in vals])
    return {"items": vals}
