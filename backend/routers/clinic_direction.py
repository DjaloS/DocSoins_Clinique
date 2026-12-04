"""Espace directeur de la clinique : tableau de bord, coordination, patients, messages. Aucun contenu médical, aucun montant."""
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field

from clinic_permissions import DEFAULT_DELEGATION, DELEGATIONS, SERVICES_TEAM, service_of, title_name
from database import db
from routers.clinic_mode import INVITE_HOURS, _hash, assert_one_lead, assert_seat, audit, clinic_access, mail_invite, seats_of, seats_used
from routers.clinic_services import _age, _hm, _page
from routers.clinic_visits import _today, _yday
from security import decrypt_json

router = APIRouter(prefix="/api/clinic/direction", tags=["clinic-direction"])

STAGES = ["Secrétariat", "Infirmier", "Médecin", "Laboratoire", "Pharmacie", "Retour des services", "Départ"]
SVC_STAGE = {"labo": "Laboratoire", "soins": "Infirmier", "pharmacie": "Pharmacie"}
SVC_LABEL = {"labo": "Laboratoire", "soins": "Soins infirmiers", "pharmacie": "Pharmacie"}
OUT = {"parti", "parti_avant_la_fin"}
OPEN = {"recue", "en_cours", "a_valider", "partielle"}
LATE_MIN = 60


def _deleg(p: dict) -> dict:
    return {**DEFAULT_DELEGATION, **(p["clinic"].get("admin_delegation") or {})}


def _need(p: dict, key: str) -> None:
    """Directeur : tout. Administratrice : seulement ce que le directeur lui a délégué. Autres rôles : 403."""
    if "directeur" in p["roles"] or ("administratrice" in p["roles"] and _deleg(p).get(key)):
        return
    raise HTTPException(403, "Réservé à la direction de la clinique.")


def _mins(now: float, iso: str | None) -> int | None:
    return round((now - datetime.fromisoformat(iso).timestamp()) / 60) if iso else None


async def _money(p: dict) -> dict:
    """Argent du jour (directeur seulement) : encaissé et reste à encaisser, consultations des médecins de la clinique."""
    from routers.clinic_visits import _today
    day = _today(p)
    uids = [m["user_id"] async for m in db.clinic_members.find({"clinic_id": p["clinic_id"], "status": "ACTIVE", "roles": "medecin"}, {"user_id": 1})]
    dids = [x["id"] async for x in db.doctors.find({"user_id": {"$in": uids}}, {"id": 1})]
    inv = await db.invoices.find({"doctor_id": {"$in": dids}, "status": "SUCCESSFUL", "paid_at": {"$gte": day}}, {"amount_gnf": 1, "paid_at": 1}).to_list(5000)
    paid_today = sum(i.get("amount_gnf") or 0 for i in inv if (i.get("paid_at") or "")[:10] == day)
    appts = await db.appointments.find({"doctor_id": {"$in": dids}, "date": day, "status": {"$in": ["COMPLETED", "ARRIVED", "IN_PROGRESS"]}, "fee_gnf": {"$gt": 0}},
                                       {"id": 1, "fee_gnf": 1}).to_list(5000)
    paid = {}
    async for i in db.invoices.find({"appointment_id": {"$in": [a["id"] for a in appts]}, "status": "SUCCESSFUL"}, {"appointment_id": 1, "amount_gnf": 1}):
        paid[i["appointment_id"]] = paid.get(i["appointment_id"], 0) + (i.get("amount_gnf") or 0)
    return {"paid_gnf": paid_today, "due_gnf": sum(max(0, a["fee_gnf"] - paid.get(a["id"], 0)) for a in appts)}


async def _people(ids: set) -> dict:
    oids = [ObjectId(i) for i in ids if i and ObjectId.is_valid(i)]
    return {str(u["_id"]): u async for u in db.users.find({"_id": {"$in": oids}}, {"ds_code": 1, "sex": 1, "birth_date": 1})}


def _stage(v: dict, vr: list[dict]) -> tuple[str | None, str | None]:
    """Étape actuelle (libellé administratif) et heure d'entrée dans cette étape."""
    h = sorted(v.get("history") or [], key=lambda e: e["at"])
    last = h[-1]["at"] if h else v.get("created_at")
    s = v["status"]
    if s == "a_venir" or s in OUT:
        return None, None
    if s == "arrive":
        return ("Infirmier", v["sent_to_nurse_at"]) if v.get("sent_to_nurse_at") else ("Secrétariat", last)
    if s in ("prepare", "en_consultation"):
        return "Médecin", max([t for t in (last, v.get("direct_at"), v.get("started_at")) if t])
    if s == "services_en_cours":
        op = sorted([r for r in vr if r["status"] in OPEN], key=lambda r: r["created_at"])
        return (SVC_STAGE[op[0]["service"]], op[0]["created_at"]) if op else ("Retour des services", last)
    return ("Retour des services", last) if s == "retour_medecin" else ("Départ", last)


def _undone(reqs: list[dict]) -> list[dict]:
    """Soins, analyses et médicaments non réalisés : service, heure, motif (jamais de résultat ni de diagnostic)."""
    out = []
    for r in reqs:
        if r["service"] == "labo" and r["status"] == "non_faite":
            at = max((e["at"] for e in r.get("history") or []), default=r["created_at"])
            out.append({"request_id": r["id"], "visit_id": r["visit_id"], "service": "labo", "at": at, "reason": decrypt_json(r.get("undone_reason")) or "—"})
        elif r["service"] == "soins":
            out += [{"request_id": r["id"], "visit_id": r["visit_id"], "service": "soins", "at": d.get("at") or r["created_at"], "reason": d.get("reason") or "—",
                     "key": f"{r['id']}-{d.get('line_id')}-{d.get('time')}"} for d in r.get("doses") or [] if d.get("status") == "non_fait"]
        elif r["service"] == "pharmacie":
            out += [{"request_id": r["id"], "visit_id": r["visit_id"], "service": "pharmacie", "at": d.get("at") or r["created_at"], "reason": d.get("reason") or "—",
                     "key": f"{r['id']}-{lid}"} for lid, d in (r.get("dispensing") or {}).items() if d.get("state") == "indisponible"]
    return out


async def _board(p: dict) -> dict:
    day = _today(p)
    now = datetime.now(timezone.utc).timestamp()
    vs = await p["repo"].find("clinic_visits", {"date": day, "status": {"$ne": "a_venir"}}, {"id": 1, "patient_id": 1, "patient_name": 1, "status": 1, "history": 1,
                                                                                          "created_at": 1, "sent_to_nurse_at": 1, "tracking_number": 1, "direct_at": 1, "started_at": 1}).to_list(1000)
    from routers.clinic_visits import _yday
    vy = await p["repo"].find("clinic_visits", {"date": _yday(p), "status": {"$nin": ["a_venir", "parti", "parti_avant_la_fin"]}},
                              {"id": 1, "patient_id": 1, "patient_name": 1, "status": 1, "history": 1, "created_at": 1, "sent_to_nurse_at": 1, "tracking_number": 1, "direct_at": 1, "started_at": 1}).to_list(500)
    yids = {v["id"] for v in vy}
    reqs = await p["repo"].find("clinic_requests", {"visit_id": {"$in": [v["id"] for v in vs + vy]}, "status": {"$ne": "annulee"}},
                                {"id": 1, "visit_id": 1, "service": 1, "status": 1, "created_at": 1, "history": 1, "doses": 1, "dispensing": 1, "undone_reason": 1}).to_list(3000)
    users = await _people({v.get("patient_id") for v in vs + vy})
    names = {v["id"]: v for v in vs + vy}
    rows = []
    for v in vy + vs:
        stage, since = _stage(v, [r for r in reqs if r["visit_id"] == v["id"]])
        if not stage:
            continue
        u = users.get(v.get("patient_id")) or {}
        m = _mins(now, since)
        late = (m or 0) > LATE_MIN and stage != "Départ"
        rows.append({"visit_id": v["id"], "patient_name": title_name(v.get("patient_name")), "ds_code": u.get("ds_code"), "sex": u.get("sex"), "age": _age(u.get("birth_date")),
                     "stage": stage, "since": since, "since_hm": _hm(p, since), "minutes": m, "late": late, "yesterday": v["id"] in yids})
    rows.sort(key=lambda x: (not x["yesterday"], not x["late"], -(x["minutes"] or 0)))
    undone = sorted(_undone([r for r in reqs if r["visit_id"] not in yids]), key=lambda x: x["at"], reverse=True)
    for x in undone:
        x.update(patient_name=names[x["visit_id"]].get("patient_name"), service_label=SVC_LABEL[x["service"]], hm=_hm(p, x["at"]))
    return {"day": day, "visits": vs, "rows": rows, "undone": undone, "reqs": reqs, "now": now}


async def _teams(p: dict) -> list[dict]:
    limits, used = await seats_of(p["clinic"]), await seats_used(p["clinic_id"])
    return [{"key": k, "label": v[0], "used": used[k], "limit": limits[k]} for k, v in SERVICES_TEAM.items()]


@router.get("/me")
async def direction_me(p: dict = Depends(clinic_access())):
    """Menu filtré par les droits : Messages toujours ; le reste selon la délégation du directeur (relu à chaque appel)."""
    d, director = _deleg(p), "directeur" in p["roles"]
    if not director and "administratrice" not in p["roles"]:
        raise HTTPException(403, "Réservé à la direction de la clinique.")
    tabs = (["tableau", "coordination", "patients"] if director or d["journeys"] else []) + ["messages"] + (["equipe"] if director or d["team"] else []) \
        + (["options"] if director or d["lists"] else [])
    return {"tabs": tabs, "is_director": director, "no_rights": not director and not any(d.get(k) for k in DELEGATIONS)}


@router.get("/dashboard")
async def direction_dashboard(offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access())):
    _need(p, "journeys")
    b = await _board(p)
    vs = b["visits"]
    admins = await p["repo"].find("clinic_members", {"roles": "administratrice", "status": "ACTIVE", "roles.0": {"$ne": "directeur"}}, {"name": 1}).to_list(5)
    d = _deleg(p)
    money = await _money(p) if "directeur" in p["roles"] else None
    return {"counts": {"today": len(vs), "inside": len(b["rows"]), "undone": sum(x["service"] in ("labo", "soins") for x in b["undone"]),
                       "done": sum(v["status"] in OUT or v["status"] == "termine" for v in vs)}, "money": money,
            **_page(b["rows"], offset, limit), "teams": await _teams(p),
            "admins": [{"name": a["name"], "rights": [DELEGATIONS[k][0] for k in DELEGATIONS if d.get(k)]} for a in admins] if "directeur" in p["roles"] else []}


@router.get("/coordination")
async def direction_coordination(p: dict = Depends(clinic_access())):
    _need(p, "journeys")
    b = await _board(p)
    flow = [{"stage": s, "count": sum(r["stage"] == s for r in b["rows"]), "late": sum(r["stage"] == s and r["late"] for r in b["rows"])} for s in STAGES]
    piles = []
    for k, s in SVC_STAGE.items():
        op = [r for r in b["reqs"] if r["service"] == k and r["status"] in OPEN]
        late = sum((_mins(b["now"], r["created_at"]) or 0) > LATE_MIN for r in op)
        if op:
            piles.append({"service": SVC_LABEL[k], "waiting": len(op), "late": late, "piling": len(op) >= 3 or late > 0})
    return {"flow": flow, "late": [r for r in b["rows"] if r["late"]], "piles": piles,
            "undone": [{k: x[k] for k in ("visit_id", "patient_name", "service_label", "hm", "reason")} for x in b["undone"]]}


@router.get("/patients")
async def direction_patients(q: str = "", offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access())):
    """Patients de la clinique : identité, dernière visite et étape. Aucun dossier médical."""
    _need(p, "journeys")
    vs = await p["repo"].find("clinic_visits", {"status": {"$ne": "a_venir"}}, {"id": 1, "patient_id": 1, "patient_name": 1, "status": 1, "date": 1, "history": 1,
                                                                             "created_at": 1, "sent_to_nurse_at": 1}).sort("created_at", -1).to_list(5000)
    last: dict[str, dict] = {}
    for v in vs:
        last.setdefault(v.get("patient_id"), v)
    users = await _people(set(last))
    today = _today(p)
    reqs = await p["repo"].find("clinic_requests", {"visit_id": {"$in": [v["id"] for v in last.values() if v["date"] == today]}, "status": {"$ne": "annulee"}},
                                {"visit_id": 1, "service": 1, "status": 1, "created_at": 1}).to_list(3000)
    s = q.strip().lower()
    rows = []
    for pid, v in last.items():
        u = users.get(pid) or {}
        if s and s not in (v.get("patient_name") or "").lower() and s not in (u.get("ds_code") or "").lower():
            continue
        stage = _stage(v, [r for r in reqs if r["visit_id"] == v["id"]])[0] if v["date"] == today or (v["date"] == _yday(p) and v["status"] not in OUT) else None
        rows.append({"patient_id": pid, "visit_id": v["id"], "patient_name": title_name(v.get("patient_name")), "ds_code": u.get("ds_code"), "sex": u.get("sex"),
                     "age": _age(u.get("birth_date")), "last_visit": v["date"], "stage": stage or ("Sorti" if v["status"] in OUT else "Terminé")})
    return _page(rows, offset, limit)


async def _messages(p: dict) -> list[dict]:
    notes = await db.notifications.find({"user_id": p["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(40)
    out = [{"id": n["id"], "read": n.get("read", False), "at": n["created_at"], "hm": _hm(p, n["created_at"]), "category": "autre",
            "title": n.get("title") or "Information", "author": "DocSoins Clinique", "text": n.get("body") or ""} for n in notes]
    if "directeur" not in p["roles"] and not _deleg(p)["journeys"]:
        return out
    b = await _board(p)
    auto = [{"id": f"undone-{x.get('key') or x['request_id']}", "at": x["at"], "category": "non_realise", "title": f"{x['service_label']} : non réalisé",
             "text": f"Motif : {x['reason']}", "patient_name": x["patient_name"], "visit_id": x["visit_id"]} for x in b["undone"]]
    auto += [{"id": f"late-{r['visit_id']}-{r['stage']}", "at": r["since"], "category": "retard", "title": f"Retard : {r['stage']} depuis plus d'1 h",
              "text": f"En {r['stage']} depuis {r['since_hm']}.", "patient_name": r["patient_name"], "visit_id": r["visit_id"]} for r in b["rows"] if r["late"]]
    seen = {x["key"] async for x in db.clinic_direction_reads.find({"clinic_id": p["clinic_id"], "user_id": p["user_id"], "key": {"$in": [a["id"] for a in auto]}}, {"key": 1})}
    out += [{**a, "read": a["id"] in seen, "hm": _hm(p, a["at"]), "author": "Alerte automatique"} for a in auto]
    return sorted(out, key=lambda x: x["at"], reverse=True)


def _msg_need(p: dict) -> None:
    """Messages : directeur et administratrice, quels que soient ses droits (alertes seulement avec « Suivre les parcours »)."""
    if not {"directeur", "administratrice"} & set(p["roles"]):
        raise HTTPException(403, "Réservé à la direction de la clinique.")


@router.get("/messages")
async def direction_messages(p: dict = Depends(clinic_access())):
    _msg_need(p)
    items = await _messages(p)
    return {"items": items, "unread": sum(not m["read"] for m in items)}


@router.post("/messages/{mid}/read")
async def direction_message_read(mid: str, p: dict = Depends(clinic_access())):
    """Marque l'alerte ou la notification comme lue (pour ce compte seulement)."""
    _msg_need(p)
    if mid.startswith(("undone-", "late-")):
        await db.clinic_direction_reads.update_one({"clinic_id": p["clinic_id"], "user_id": p["user_id"], "key": mid},
                                                   {"$setOnInsert": {"id": str(uuid.uuid4()), "at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    else:
        await db.notifications.update_one({"id": mid, "user_id": p["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


@router.get("/visits/{vid}/suivi")
async def direction_suivi(vid: str, p: dict = Depends(clinic_access())):
    """Fiche de suivi administrative : étapes, heures et durées. Jamais le dossier médical."""
    _need(p, "journeys")
    v = await p["repo"].find_one("clinic_visits", {"id": vid}, {"patient_id": 1, "patient_name": 1, "status": 1, "history": 1, "date": 1, "created_at": 1, "sent_to_nurse_at": 1})
    if not v:
        raise HTTPException(404, "Visite introuvable.")
    reqs = await p["repo"].find("clinic_requests", {"visit_id": vid, "status": {"$ne": "annulee"}}, {"service": 1, "status": 1, "created_at": 1, "history": 1}).to_list(50)
    ev = [{"at": e["at"], "label": {"arrive": "Arrivée au secrétariat", "prepare": "Préparé par l'infirmier", "en_consultation": "Chez le médecin",
                                    "services_en_cours": "Envoyé aux services", "retour_medecin": "Retour des services", "termine": "Consultation terminée (Caisse)",
                                    "parti": "Sorti", "parti_avant_la_fin": "Parti avant la fin"}.get(e["status"], e["status"])} for e in v.get("history") or []]
    if v.get("sent_to_nurse_at"):
        ev.append({"at": v["sent_to_nurse_at"], "label": "Envoyé à l'infirmier"})
    for r in reqs:
        ev.append({"at": r["created_at"], "label": f"{SVC_LABEL[r['service']]} : demande reçue"})
        ev += [{"at": e["at"], "label": f"{SVC_LABEL[r['service']]} : {'terminé' if e['status'] in ('prete', 'faite', 'delivree') else 'non réalisé' if e['status'] == 'non_faite' else 'en cours'}"}
               for e in r.get("history") or [] if e["status"] in ("en_cours", "prete", "faite", "delivree", "non_faite", "partielle")]
    ev.sort(key=lambda e: e["at"])
    now = datetime.now(timezone.utc).timestamp()
    for a, b in zip(ev, ev[1:] + [None]):
        a["hm"] = _hm(p, a["at"])
        a["minutes"] = round((datetime.fromisoformat(b["at"]).timestamp() - datetime.fromisoformat(a["at"]).timestamp()) / 60) if b else (
            None if v["status"] in OUT else _mins(now, a["at"]))
    u = (await _people({v.get("patient_id")})).get(v.get("patient_id")) or {}
    stage = _stage(v, reqs)[0] if v["date"] == _today(p) or (v["date"] == _yday(p) and v["status"] not in OUT) else None
    return {"patient_name": title_name(v.get("patient_name")), "ds_code": u.get("ds_code"), "sex": u.get("sex"), "age": _age(u.get("birth_date")),
            "date": v["date"], "stage": stage or ("Sorti" if v["status"] in OUT else "Terminé"), "events": ev}


# ---------- Équipe et droits (directeur ; administratrice si « Gérer l'équipe » délégué) ----------

TEAM_ACTIONS = ["Invitation envoyée", "Invitation renvoyée", "Lien d'invitation créé", "Invitation annulée", "Invitation acceptée", "Responsable nommé",
                "Accès suspendu", "Accès réactivé", "Retiré du service", "Délégation de l'administratrice modifiée", "Droit de l'administratrice modifié", "Membre modifié"]
LEVEL_LABEL = {"responsable": "Responsable", "agent": "Agent"}


def _fn(svc: str, level: str) -> str:
    f = SERVICES_TEAM[svc][3]
    return f[1] if svc == "laboratoire" and level == "agent" else f[0]


def _link(token: str) -> str:
    return f"{os.environ['FRONTEND_URL'].rstrip('/')}/clinique/invitation/{token}"


async def _team_rows(p: dict) -> tuple[list, list]:
    ms = [m for m in await p["repo"].find("clinic_members", {"status": {"$in": ["ACTIVE", "DISABLED"]}}, {"signature_png": 0}).sort("name", 1).to_list(500)]
    invs = await p["repo"].find("clinic_invites", {"status": "PENDING", "service": {"$in": list(SERVICES_TEAM)}}, {"token_hash": 0}).sort("created_at", -1).to_list(200)
    return ms, invs


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/team")
async def direction_team(p: dict = Depends(clinic_access())):
    _need(p, "team")
    ms, invs = await _team_rows(p)
    limits, used = await seats_of(p["clinic"]), await seats_used(p["clinic_id"])
    now = _iso()
    lead = {service_of(m) for m in ms if m["status"] == "ACTIVE" and m.get("level") == "responsable"} | {i.get("service") for i in invs if i.get("level") == "responsable" and i["expires_at"] > now}
    last = {}
    for m in ms:
        a = await db.clinic_audit.find_one({"clinic_id": p["clinic_id"], "user_id": m["user_id"]}, {"at": 1}, sort=[("at", -1)])
        last[m["id"]] = a["at"] if a else None
    me_ = p["member_id"]
    members = [{"id": m["id"], "name": m.get("name") or m.get("email"), "email": m.get("email"), "service": service_of(m),
                "service_label": SERVICES_TEAM[service_of(m)][0] if service_of(m) else ("Direction" if "directeur" in m["roles"] else "Administration"),
                "level": m.get("level"), "role_label": LEVEL_LABEL.get(m.get("level")) or ("Directeur" if "directeur" in m["roles"] else "Administratrice"),
                "state": "Actif" if m["status"] == "ACTIVE" else "Suspendu", "last_at": last[m["id"]], "self": m["id"] == me_,
                "manageable": bool(service_of(m)) and m["id"] != me_} for m in ms]
    invites = [{"id": i["id"], "email": i["email"], "service": i.get("service"), "service_label": SERVICES_TEAM.get(i.get("service") or "", ("Direction",))[0],
                "level": i.get("level"), "role_label": LEVEL_LABEL.get(i.get("level"), ""), "state": "Invitation envoyée" if i["expires_at"] > now else "Invitation expirée",
                "expires_at": i["expires_at"]} for i in invs]
    out = {"services": [{"key": k, "label": v[0], "used": used[k], "limit": limits[k], "full": used[k] >= limits[k], "has_lead": k in lead} for k, v in SERVICES_TEAM.items()],
           "members": members, "invites": invites, "is_director": "directeur" in p["roles"]}
    if "directeur" in p["roles"]:
        admins = [m.get("name") for m in ms if "administratrice" in m["roles"] and "directeur" not in m["roles"]]
        out["delegation"] = {**_deleg(p), "admin_name": admins[0] if admins else None}
    return out


class AddIn(BaseModel):
    email: EmailStr
    service: str = Field(max_length=40)
    level: str = Field(default="agent", pattern="^(agent|responsable)$")
    send: bool = True


async def _new_invite(p: dict, body: AddIn) -> tuple[dict, str]:
    email = body.email.strip().lower()
    if await db.users.find_one({"email": email, "role": "admin"}, {"_id": 1}):
        raise HTTPException(400, "Un compte d'administration DocSoins ne peut pas rejoindre une clinique.")
    if await p["repo"].find_one("clinic_members", {"email": email, "status": {"$in": ["ACTIVE", "DISABLED"]}}, {"id": 1}) \
            or await p["repo"].find_one("clinic_invites", {"email": email, "status": "PENDING", "expires_at": {"$gt": _iso()}}, {"id": 1}):
        raise HTTPException(409, "Cette adresse est déjà dans l'équipe.")
    u = await db.users.find_one({"email": email}, {"_id": 1})
    if u and await p["repo"].find_one("clinic_members", {"user_id": str(u["_id"])}, {"id": 1}):
        raise HTTPException(409, "Cette adresse est déjà dans l'équipe.")
    svc, role = body.service, SERVICES_TEAM[body.service][2]
    limits, used = await seats_of(p["clinic"]), await seats_used(p["clinic_id"])
    if used[svc] >= limits[svc]:
        raise HTTPException(409, f"Le service est complet : retirez quelqu'un d'abord ({SERVICES_TEAM[svc][0]} {used[svc]}/{limits[svc]}).")
    if body.level == "responsable":
        try:
            await assert_one_lead(p["clinic_id"], svc)
        except HTTPException:
            raise HTTPException(409, "Le service a déjà un responsable : nommez-le depuis « Gérer », l'ancien deviendra agent.")
    token = secrets.token_urlsafe(32)
    inv = {"id": str(uuid.uuid4()), "clinic_id": p["clinic_id"], "email": email, "name": email.split("@")[0], "roles": [role], "status": "PENDING",
           "token_hash": _hash(token), "invited_by": p["user_id"], "created_at": _iso(), "expires_at": (datetime.now(timezone.utc) + timedelta(hours=INVITE_HOURS)).isoformat(),
           "service": svc, "function": _fn(svc, body.level), "level": body.level, "phone": ""}
    await db.clinic_invites.insert_one(dict(inv))
    return inv, token


@router.post("/team/invite")
async def direction_invite(body: AddIn, p: dict = Depends(clinic_access())):
    """Un e-mail, un service, un rôle : les droits viennent du service et du rôle. Aucun mot de passe saisi par le directeur."""
    _need(p, "team")
    if body.service not in SERVICES_TEAM:
        raise HTTPException(403, "Seuls les 5 services s'ajoutent ici ; les comptes de direction sont gérés par la plateforme.")
    inv, token = await _new_invite(p, body)
    status = await mail_invite(p["clinic"], inv, token) if body.send else None
    await audit(p["clinic_id"], p["user"], p["roles"], "Invitation envoyée" if body.send else "Lien d'invitation créé",
                f"{_by(p)} a ajouté {inv['email']} ({SERVICES_TEAM[inv['service']][0]} · {LEVEL_LABEL[inv['level']]})" + ("" if body.send else " · lien copié"))
    return {"id": inv["id"], "email": inv["email"], "email_status": status, "link": None if body.send else _link(token), "expires_at": inv["expires_at"]}


async def _pending(p: dict, iid: str) -> dict:
    inv = await p["repo"].find_one("clinic_invites", {"id": iid, "status": "PENDING"})
    if not inv or not inv.get("service"):
        raise HTTPException(404, "Invitation introuvable.")
    return inv


async def _renew(p: dict, inv: dict) -> tuple[dict, str]:
    token = secrets.token_urlsafe(32)
    if inv["expires_at"] <= _iso():
        await assert_seat(p["clinic"], inv["roles"], invite_id=inv["id"])
    inv = await p["repo"].update("clinic_invites", {"id": inv["id"]}, {"$set": {"token_hash": _hash(token), "created_at": _iso(),
                                                                              "expires_at": (datetime.now(timezone.utc) + timedelta(hours=INVITE_HOURS)).isoformat()}})
    return inv, token


@router.post("/team/invites/{iid}/resend")
async def direction_resend(iid: str, p: dict = Depends(clinic_access())):
    """Nouveau lien envoyé par e-mail ; l'ancien ne marche plus."""
    _need(p, "team")
    inv, token = await _renew(p, await _pending(p, iid))
    status = await mail_invite(p["clinic"], inv, token)
    await audit(p["clinic_id"], p["user"], p["roles"], "Invitation renvoyée", f"{_by(p)} a renvoyé l'invitation de {inv['email']}")
    return {"id": iid, "email_status": status, "expires_at": inv["expires_at"]}


@router.post("/team/invites/{iid}/link")
async def direction_invite_link(iid: str, p: dict = Depends(clinic_access())):
    """Lien personnel à envoyer par WhatsApp : une seule utilisation, valable 7 jours ; l'ancien lien ne marche plus."""
    _need(p, "team")
    inv, token = await _renew(p, await _pending(p, iid))
    await audit(p["clinic_id"], p["user"], p["roles"], "Lien d'invitation créé", f"{_by(p)} a copié le lien d'invitation de {inv['email']}")
    return {"link": _link(token), "expires_at": inv["expires_at"]}


@router.delete("/team/invites/{iid}")
async def direction_cancel(iid: str, p: dict = Depends(clinic_access())):
    _need(p, "team")
    inv = await _pending(p, iid)
    await p["repo"].update("clinic_invites", {"id": iid}, {"$set": {"status": "CANCELLED"}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Invitation annulée", f"{_by(p)} a annulé l'invitation de {inv['email']} ({SERVICES_TEAM[inv['service']][0]}) · place libérée")
    return {"ok": True}


class DelegIn(BaseModel):
    team: bool
    lists: bool
    journeys: bool


@router.put("/delegation")
async def direction_delegation(body: DelegIn, p: dict = Depends(clinic_access())):
    """Directeur seul. Journal : une ligne par interrupteur modifié, qui dit ce qui a changé."""
    if "directeur" not in p["roles"]:
        raise HTTPException(403, "Seul le directeur règle les droits de l'administratrice.")
    old, new = _deleg(p), body.model_dump()
    await db.clinic_tenants.update_one({"id": p["clinic_id"]}, {"$set": {"admin_delegation": new}})
    adm = await p["repo"].find_one("clinic_members", {"roles": "administratrice", "status": "ACTIVE", "roles.0": {"$ne": "directeur"}}, {"name": 1})
    who, me_ = (adm or {}).get("name") or "l'administratrice", p["user"].get("name")
    for k, on in new.items():
        if bool(old.get(k)) != on:
            await audit(p["clinic_id"], p["user"], p["roles"], "Droit de l'administratrice modifié",
                        f"{me_} a activé « {DELEGATIONS[k][0]} » pour {who}" if on else f"{me_} a retiré « {DELEGATIONS[k][0]} » à {who}")
    return new


async def _target(p: dict, mid: str) -> dict:
    m = await p["repo"].find_one("clinic_members", {"id": mid, "status": {"$in": ["ACTIVE", "DISABLED"]}}, {"signature_png": 0})
    if not m:
        raise HTTPException(404, "Collaborateur introuvable.")
    if mid == p["member_id"]:
        raise HTTPException(403, "Vous ne pouvez pas modifier votre propre accès.")
    if not service_of(m) or {"directeur", "administratrice"} & set(m["roles"]):
        raise HTTPException(403, "Les comptes de direction ne se gèrent pas ici.")
    return m


def _label(m: dict) -> str:
    return f"{m.get('name') or m.get('email')} ({SERVICES_TEAM[service_of(m)][0]})"


def _by(p: dict) -> str:
    return p["user"].get("name") or "La direction"


@router.post("/team/{mid}/lead")
async def direction_lead(mid: str, p: dict = Depends(clinic_access())):
    """Nommer responsable : l'ancien responsable du service devient agent."""
    _need(p, "team")
    m = await _target(p, mid)
    svc = service_of(m)
    if m["status"] != "ACTIVE":
        raise HTTPException(409, "Réactivez d'abord l'accès de cette personne.")
    if m.get("level") == "responsable":
        raise HTTPException(409, "Cette personne est déjà responsable.")
    old = await p["repo"].find_one("clinic_members", {"status": "ACTIVE", "level": "responsable", "service": svc, "id": {"$ne": mid}}, {"id": 1, "name": 1})
    if old:
        await p["repo"].update("clinic_members", {"id": old["id"]}, {"$set": {"level": "agent", "function": _fn(svc, "agent"), **({"can_validate_lab": False} if svc == "laboratoire" else {})}})
    await p["repo"].update("clinic_members", {"id": mid}, {"$set": {"level": "responsable", "function": _fn(svc, "responsable"), **({"can_validate_lab": True} if svc == "laboratoire" else {})}})
    msg = f"{m.get('name')} est responsable de {SERVICES_TEAM[svc][0]}." + (f" {old['name']} devient agent." if old else "")
    await audit(p["clinic_id"], p["user"], p["roles"], "Responsable nommé", f"{_by(p)} a nommé {m.get('name')} responsable de {SERVICES_TEAM[svc][0]}" + (f" ; {old['name']} devient agent" if old else ""))
    return {"message": msg}


@router.post("/team/{mid}/suspend")
async def direction_suspend(mid: str, p: dict = Depends(clinic_access())):
    """Accès coupé immédiatement : chaque requête relit l'adhésion active."""
    _need(p, "team")
    m = await _target(p, mid)
    await p["repo"].update("clinic_members", {"id": mid}, {"$set": {"status": "DISABLED"}})
    if ObjectId.is_valid(m["user_id"]):
        await db.users.update_one({"_id": ObjectId(m["user_id"]), "active_clinic_id": p["clinic_id"]}, {"$unset": {"active_clinic_id": ""}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Accès suspendu", f"{_by(p)} a suspendu {_label(m)}")
    return {"message": f"Accès de {m.get('name')} suspendu."}


@router.post("/team/{mid}/reactivate")
async def direction_reactivate(mid: str, p: dict = Depends(clinic_access())):
    _need(p, "team")
    m = await _target(p, mid)
    limits, used = await seats_of(p["clinic"]), await seats_used(p["clinic_id"], mid)
    svc = service_of(m)
    if used[svc] >= limits[svc]:
        raise HTTPException(409, "Le service est complet : retirez quelqu'un d'abord.")
    lead = m.get("level") == "responsable" and await p["repo"].find_one("clinic_members", {"status": "ACTIVE", "level": "responsable", "service": svc, "id": {"$ne": mid}}, {"id": 1})
    await p["repo"].update("clinic_members", {"id": mid}, {"$set": {"status": "ACTIVE", **({"level": "agent", "function": _fn(svc, "agent")} if lead else {})}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Accès réactivé", f"{_by(p)} a réactivé {_label(m)}" + (" (agent : le service a déjà un responsable)" if lead else ""))
    return {"message": f"Accès de {m.get('name')} réactivé" + (" comme agent : le service a déjà un responsable." if lead else ".")}


@router.post("/team/{mid}/remove")
async def direction_remove(mid: str, p: dict = Depends(clinic_access())):
    """Retirer du service : la place se libère ; l'historique reste dans le journal."""
    _need(p, "team")
    m = await _target(p, mid)
    # Suppression douce : la fiche reste (statut REMOVED) ; user_id libéré pour permettre une nouvelle invitation.
    await p["repo"].update("clinic_members", {"id": mid}, {"$set": {"status": "REMOVED", "removed_user_id": m["user_id"], "user_id": f"removed:{m['user_id']}:{uuid.uuid4().hex[:8]}",
                                                                "removed_at": _iso(), "removed_by": p["user"].get("name")}})
    if ObjectId.is_valid(m["user_id"]):
        await db.users.update_one({"_id": ObjectId(m["user_id"]), "active_clinic_id": p["clinic_id"]}, {"$unset": {"active_clinic_id": ""}})
    await audit(p["clinic_id"], p["user"], p["roles"], "Retiré du service", f"{_by(p)} a retiré {_label(m)} · place libérée")
    return {"message": f"{m.get('name')} est retiré(e) du service. La place est libérée."}


@router.get("/team/journal")
async def direction_journal(offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=50), p: dict = Depends(clinic_access())):
    _need(p, "team")
    rows = await p["repo"].find("clinic_audit", {"action": {"$in": TEAM_ACTIONS}}, {"action": 1, "target": 1, "user_name": 1, "at": 1}).sort("at", -1).to_list(2000)
    items = []
    adm = await p["repo"].find_one("clinic_members", {"roles": "administratrice", "status": "ACTIVE", "roles.0": {"$ne": "directeur"}}, {"name": 1})
    who = (adm or {}).get("name") or "l'administratrice"
    for x in rows:
        it = {"at": x["at"], "when": datetime.fromisoformat(x["at"]).astimezone(ZoneInfo(p["clinic"].get("timezone") or "Africa/Conakry")).strftime("%d/%m %H h %M"),
              "by": x.get("user_name"), "action": x["action"], "target": x.get("target") or "", "count": 1}
        if it["action"] == "Délégation de l'administratrice modifiée":  # anciennes lignes : même phrase que les nouvelles
            it["action"], it["target"] = "Droit de l'administratrice modifié", f"{it['by']} a modifié les droits de {who} : {it['target'] or 'aucun droit'}"
        prev = items[-1] if items else None
        if prev and (prev["by"], prev["action"], prev["target"]) == (it["by"], it["action"], it["target"]):
            prev["count"] += 1  # lignes identiques consécutives regroupées
            continue
        items.append(it)
    return _page(items, offset, limit)

