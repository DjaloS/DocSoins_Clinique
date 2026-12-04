"""Équipe (suite) : délégation, service du responsable, demandes d'augmentation, nombres par service (admin DocSoins), listes modifiables."""
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from clinic_catalogs import TUBES, ensure_catalogs
from clinic_permissions import DEFAULT_DELEGATION, DELEGATIONS, SEAT_KEYS, SEAT_LABELS, SERVICES_TEAM, service_of
from database import db
from mailer import deliver
from routers.audit import log_admin_action
from routers.clinic_mode import _admin, audit, clinic_access, seats_of, seats_used

router = APIRouter(prefix="/api/clinic", tags=["clinic-team"])
admin_router = APIRouter(prefix="/api/admin/clinic-mode", tags=["clinic-admin"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------- Délégation (directeur seulement) ----------

class DelegationIn(BaseModel):
    team: bool
    lists: bool
    journeys: bool


@router.put("/team/delegation")
async def set_delegation(body: DelegationIn, p: dict = Depends(clinic_access("team", "w"))):
    if "directeur" not in p["roles"]:
        raise HTTPException(403, "Seul le directeur règle les droits de l'administratrice.")
    d = body.model_dump()
    old = {**DEFAULT_DELEGATION, **(p["clinic"].get("admin_delegation") or {})}
    if old == {**DEFAULT_DELEGATION, **d}:
        return old
    await db.clinic_tenants.update_one({"id": p["clinic_id"]}, {"$set": {"admin_delegation": d}})
    adm = await p["repo"].find_one("clinic_members", {"roles": "administratrice", "status": "ACTIVE", "roles.0": {"$ne": "directeur"}}, {"name": 1})
    who, me_ = (adm or {}).get("name") or "l'administratrice", p["user"].get("name")
    for k, on in d.items():
        if bool(old.get(k)) != on:
            await audit(p["clinic_id"], p["user"], p["roles"], "Droit de l'administratrice modifié",
                        f"{me_} a activé « {DELEGATIONS[k][0]} » pour {who}" if on else f"{me_} a retiré « {DELEGATIONS[k][0]} » à {who}")
    return {**DEFAULT_DELEGATION, **d}


# ---------- Responsable : son équipe (lecture) et l'activité de son service ----------

@router.get("/my-service")
async def my_service(p: dict = Depends(clinic_access())):
    m, svc = p["member"], service_of(p["member"])
    if m.get("level") != "responsable" or not svc:
        raise HTTPException(403, "Réservé au responsable du service.")
    r = p["repo"]
    team = [x for x in await r.find("clinic_members", None, {"signature_png": 0}).sort("name", 1).to_list(500) if service_of(x) == svc]
    ids = [x["user_id"] for x in team]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    acts = await r.find("clinic_audit", {"user_id": {"$in": ids}, "at": {"$gte": today}, "action": {"$ne": "Accès refusé"}},
                        {"action": 1, "user_name": 1, "at": 1}).sort("at", -1).limit(15).to_list(15)
    per = {}
    async for a in db.clinic_audit.find({"clinic_id": p["clinic_id"], "user_id": {"$in": ids}, "at": {"$gte": today}}, {"user_id": 1}):
        per[a["user_id"]] = per.get(a["user_id"], 0) + 1
    return {"service": svc, "label": SEAT_LABELS[svc], "today": {x["id"]: per.get(x["user_id"], 0) for x in team}, "seats": {"used": (await seats_used(p["clinic_id"]))[svc], "limit": (await seats_of(p["clinic"]))[svc]},
            "members": [{k: x.get(k) for k in ("id", "name", "email", "function", "level", "status")} for x in team],
            "actions_today": await r.count("clinic_audit", {"user_id": {"$in": ids}, "at": {"$gte": today}}),
            "last": [{k: a.get(k) for k in ("action", "user_name", "at")} for a in acts]}


# ---------- Demandes d'augmentation ----------

class SeatAskIn(BaseModel):
    service: str
    wanted: int = Field(ge=1, le=500)
    message: str = Field(default="", max_length=500)


@router.post("/team/seat-requests")
async def ask_seats(body: SeatAskIn, p: dict = Depends(clinic_access("team", "w"))):
    if body.service not in SEAT_KEYS:
        raise HTTPException(400, "Service inconnu.")
    limit = (await seats_of(p["clinic"]))[body.service]
    if body.wanted <= limit:
        raise HTTPException(400, f"Indiquez un nombre supérieur à {limit}.")
    if await p["repo"].find_one("clinic_seat_requests", {"service": body.service, "status": "PENDING"}, {"id": 1}):
        raise HTTPException(409, "Une demande est déjà en cours pour ce service.")
    doc = await p["repo"].insert("clinic_seat_requests", {"id": str(uuid.uuid4()), "clinic_name": p["clinic"]["name"], "service": body.service,
                                                          "current": limit, "wanted": body.wanted, "message": body.message.strip(),
                                                          "status": "PENDING", "by": p["user_id"], "by_name": p["user"].get("name"), "at": _now()})
    await audit(p["clinic_id"], p["user"], p["roles"], "Augmentation demandée", f"{SEAT_LABELS[body.service]} : {limit} vers {body.wanted}")
    return doc


class SeatDecisionIn(BaseModel):
    decision: str = Field(pattern="^(accept|refuse)$")
    value: int | None = Field(default=None, ge=0, le=500)
    note: str = Field(default="", max_length=300)


@admin_router.get("/seat-requests")
async def admin_seat_requests(user: dict = Depends(_admin)):
    items = await db.clinic_seat_requests.find({}, {"_id": 0}).sort("at", -1).limit(100).to_list(100)
    return {"items": [{**i, "service_label": SEAT_LABELS.get(i["service"], i["service"])} for i in items]}


@admin_router.post("/seat-requests/{rid}")
async def admin_decide(rid: str, body: SeatDecisionIn, user: dict = Depends(_admin)):
    req = await db.clinic_seat_requests.find_one({"id": rid, "status": "PENDING"}, {"_id": 0})
    if not req:
        raise HTTPException(404, "Demande introuvable ou déjà traitée.")
    value = (body.value if body.value is not None else req["wanted"]) if body.decision == "accept" else None
    status = "REFUSED" if body.decision == "refuse" else "ACCEPTED" if value == req["wanted"] else "MODIFIED"
    if value is not None:
        clinic = await db.clinic_tenants.find_one({"id": req["clinic_id"]}, {"_id": 0})
        await seats_of(clinic)
        await db.clinic_tenants.update_one({"id": req["clinic_id"]}, {"$set": {f"seats.{req['service']}": value}})
    await db.clinic_seat_requests.update_one({"id": rid}, {"$set": {"status": status, "granted": value, "note": body.note.strip(),
                                                                    "decided_at": _now(), "decided_by": str(user["_id"])}})
    label = SEAT_LABELS[req["service"]]
    text = {"ACCEPTED": f"acceptée : {value} places", "MODIFIED": f"acceptée avec {value} places (demandé : {req['wanted']})", "REFUSED": "refusée"}[status]
    await log_admin_action(str(user["_id"]), "CLINIC_SEATS", req["clinic_id"], f"{label} : demande {text}")
    await audit(req["clinic_id"], None, [], "Demande d'augmentation traitée", f"{label} : {text}")
    requester = await db.users.find_one({"_id": ObjectId(req["by"])}) if ObjectId.is_valid(req.get("by") or "") else None
    await deliver(requester, "info", f"Demande d'augmentation {text.split(' ')[0]}",
                  [f"{label} : votre demande ({req['current']} vers {req['wanted']} places) est {text}.", *([body.note.strip()] if body.note.strip() else [])])
    return {"status": status, "granted": value}


class SeatsIn(BaseModel):
    seats: dict[str, int]


@admin_router.put("/clinics/{clinic_id}/seats")
async def admin_seats(clinic_id: str, body: SeatsIn, user: dict = Depends(_admin)):
    clinic = await db.clinic_tenants.find_one({"id": clinic_id}, {"_id": 0})
    if not clinic:
        raise HTTPException(404, "Clinique introuvable.")
    cur = await seats_of(clinic)
    new = {k: v for k, v in body.seats.items() if k in SEAT_KEYS and isinstance(v, int) and 0 <= v <= 500}
    if len(new) != len(body.seats):
        raise HTTPException(400, "Nombres attendus entre 0 et 500, services connus seulement.")
    await db.clinic_tenants.update_one({"id": clinic_id}, {"$set": {f"seats.{k}": v for k, v in new.items()}})
    changes = "; ".join(f"{SEAT_LABELS[k]} {cur[k]} vers {v}" for k, v in new.items() if cur[k] != v) or "aucun changement"
    await log_admin_action(str(user["_id"]), "CLINIC_SEATS", clinic_id, changes)
    await audit(clinic_id, None, [], "Nombres de comptes modifiés par DocSoins", changes)
    return {"limits": {**cur, **new}, "used": await seats_used(clinic_id)}


# ---------- Listes modifiables : analyses, bilans, soins ----------

LIST_KINDS = {"lab": "analyses", "panel": "bilans", "care": "soins"}


class ListItemIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    family: str = Field(default="", max_length=60)
    tube: str = Field(default="", max_length=20)
    exams: list[str] = Field(default_factory=list, max_length=30)
    product: str = Field(default="", max_length=80)
    dose: str = Field(default="", max_length=40)
    route: str = Field(default="", max_length=30)
    duration: str = Field(default="", max_length=30)
    active: bool = True


def _fields(kind: str, b: ListItemIn) -> dict:
    if kind == "lab":
        if b.tube and b.tube not in TUBES:
            raise HTTPException(400, "Tube inconnu.")
        return {"name": b.name.strip(), "family": b.family.strip() or "Autres", "tube": b.tube or "jaune", "tube_label": TUBES[b.tube or "jaune"], "active": b.active}
    if kind == "panel":
        return {"name": b.name.strip(), "exams": [e.strip() for e in b.exams if e.strip()], "active": b.active}
    return {"name": b.name.strip(), "product": b.product.strip(), "dose": b.dose.strip(), "route": b.route.strip(), "duration": b.duration.strip() or "1 jour", "active": b.active}


def _kind(kind: str) -> str:
    if kind not in LIST_KINDS:
        raise HTTPException(404, "Liste inconnue.")
    return kind


@router.get("/lists/{kind}")
async def list_items(kind: str, p: dict = Depends(clinic_access("catalogs", "w"))):
    await ensure_catalogs(p["clinic_id"])
    items = await p["repo"].find("clinic_catalog", {"kind": _kind(kind)}, {"clinic_id": 0}).sort("name", 1).to_list(1000)
    return {"items": items, "tubes": TUBES}


@router.post("/lists/{kind}")
async def list_add(kind: str, body: ListItemIn, p: dict = Depends(clinic_access("catalogs", "w"))):
    f = _fields(_kind(kind), body)
    if await p["repo"].find_one("clinic_catalog", {"kind": kind, "name": f["name"]}, {"id": 1}):
        raise HTTPException(409, "Cet élément existe déjà dans la liste.")
    doc = await p["repo"].insert("clinic_catalog", {"id": str(uuid.uuid4()), "kind": kind, "keywords": "", "times": ["10:00"] if kind == "care" else None, **f})
    await audit(p["clinic_id"], p["user"], p["roles"], f"Liste des {LIST_KINDS[kind]} : ajout", f["name"])
    return doc


@router.put("/lists/{kind}/{item_id}")
async def list_edit(kind: str, item_id: str, body: ListItemIn, p: dict = Depends(clinic_access("catalogs", "w"))):
    f = _fields(_kind(kind), body)
    doc = await p["repo"].update("clinic_catalog", {"id": item_id, "kind": kind}, {"$set": f})
    if not doc:
        raise HTTPException(404, "Élément introuvable.")
    await audit(p["clinic_id"], p["user"], p["roles"], f"Liste des {LIST_KINDS[kind]} : modification", f"{f['name']}{'' if f['active'] else ' (retiré)'}")
    return doc
