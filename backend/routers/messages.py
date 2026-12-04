"""Messagerie interne médecin ↔ secrétariat (option Secrétariat active) : aucune information médicale."""
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_roles
from database import db
from secretariat import secretariat_state

router = APIRouter(prefix="/api/messages", tags=["messages"])
QUICK = ["Patient suivant", "Pause 10 min", "J'ai du retard", "Appelez-moi"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _team(user: dict) -> tuple[str, list[dict]]:
    """Propriétaire du cabinet + membres autorisés ; refus serveur si option inactive ou secrétaire suspendue."""
    uid = str(user["_id"])
    if user["role"] == "secretary":
        owner = user.get("team_owner_id")
        if not owner or user.get("team_suspended_at") or user.get("account_status") in ("SUSPENDED", "REVOKED"):
            raise HTTPException(403, "Messagerie indisponible pour ce compte")
    else:
        owner = uid
    if not (await secretariat_state(owner))["active"]:
        raise HTTPException(403, "Messagerie disponible uniquement avec l'option Secrétariat active")
    recent = (datetime.now(timezone.utc) - timedelta(seconds=150)).isoformat()
    doc = await db.users.find_one({"_id": ObjectId(owner)}, {"name": 1, "role": 1, "presence_at": 1})
    members = [{"id": owner, "name": (doc or {}).get("name", "Médecin"), "role": "doctor", "online": ((doc or {}).get("presence_at") or "") >= recent, "seen_at": (doc or {}).get("presence_at")}]
    async for m in db.users.find({"role": "secretary", "team_owner_id": owner, "account_status": {"$nin": ["REVOKED", "SUSPENDED"]},
                                  "team_suspended_at": {"$exists": False}}, {"name": 1, "presence_at": 1}):
        members.append({"id": str(m["_id"]), "name": m.get("name", "Secrétaire"), "role": "secretary", "online": (m.get("presence_at") or "") >= recent, "seen_at": m.get("presence_at")})
    return owner, members


def _conv_ok(conv: str, uid: str, members: list[dict]) -> bool:
    ids = {m["id"] for m in members}
    if conv == "cabinet":
        return uid in ids
    a, _, b = conv.partition(":")
    return uid in (a, b) and a in ids and b in ids and a != b


def _pair(a: str, b: str) -> str:
    return ":".join(sorted([a, b]))


@router.get("/unread")
async def unread(user: dict = Depends(require_roles("doctor", "secretary"))):
    try:
        owner, _ = await _team(user)
    except HTTPException:
        return {"enabled": False, "count": 0}
    uid = str(user["_id"])
    n = await db.messages.count_documents({"owner_id": owner, "from_id": {"$ne": uid}, "read_by": {"$ne": uid},
                                           "$or": [{"conv_id": "cabinet"}, {"conv_id": {"$regex": f"(^|:){uid}($|:)"}}]})
    return {"enabled": True, "count": n}


@router.post("/ping")
async def ping(user: dict = Depends(require_roles("doctor", "secretary"))):
    """Signal de présence (session ouverte), envoyé chaque minute."""
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"presence_at": datetime.now(timezone.utc).isoformat()}})
    return {"ok": True}


@router.get("/conversations")
async def conversations(user: dict = Depends(require_roles("doctor", "secretary"))):
    owner, members = await _team(user)
    uid = str(user["_id"])
    convs = [{"id": "cabinet", "name": "Secrétariat du cabinet", "kind": "group"}] + [
        {"id": _pair(uid, m["id"]), "name": m["name"], "kind": "direct", "role": m["role"], "online": m["online"], "seen_at": m["seen_at"]} for m in members if m["id"] != uid]
    for c in convs:
        last = await db.messages.find_one({"owner_id": owner, "conv_id": c["id"]}, {"_id": 0}, sort=[("created_at", -1)])
        c["last"] = {"text": last["text"] or "Carte patient", "at": last["created_at"]} if last else None
        c["unread"] = await db.messages.count_documents({"owner_id": owner, "conv_id": c["id"], "from_id": {"$ne": uid}, "read_by": {"$ne": uid}})
        lin = await db.messages.find_one({"owner_id": owner, "conv_id": c["id"], "from_id": {"$ne": uid}}, {"_id": 0}, sort=[("created_at", -1)])
        c["last_in"] = {"text": lin["text"] or "Carte patient", "at": lin["created_at"], "from": lin.get("from_name")} if lin else None
    return {"items": convs, "quick_replies": QUICK, "me": uid}


@router.get("/{conv_id}")
async def thread(conv_id: str, user: dict = Depends(require_roles("doctor", "secretary"))):
    owner, members = await _team(user)
    uid = str(user["_id"])
    if not _conv_ok(conv_id, uid, members):
        raise HTTPException(403, "Conversation non autorisée")
    items = await db.messages.find({"owner_id": owner, "conv_id": conv_id}, {"_id": 0}).sort("created_at", 1).to_list(300)
    await db.messages.update_many({"owner_id": owner, "conv_id": conv_id, "from_id": {"$ne": uid}, "read_by": {"$ne": uid}},
                                  {"$addToSet": {"read_by": uid}, "$set": {"read_at": _now()}})
    await db.notifications.update_many({"user_id": uid, "kind": "message", "conv_id": conv_id, "read": False}, {"$set": {"read": True}})
    others = {m["id"] for m in members} - {uid}
    for m in items:
        m["mine"] = m["from_id"] == uid
        m["read"] = bool(set(m.get("read_by") or []) & others)
    return {"items": items}


class PatientCard(BaseModel):
    appointment_id: str


class MessageIn(BaseModel):
    conv_id: str = Field(max_length=80)
    text: str = Field(default="", max_length=1000)
    patient_card: PatientCard | None = None


def _abbr(name: str) -> str:
    parts = (name or "").split()
    return " ".join(parts[:1] + [f"{p[0]}." for p in parts[1:2]]) if parts else "Patient"


@router.post("")
async def send(body: MessageIn, user: dict = Depends(require_roles("doctor", "secretary"))):
    owner, members = await _team(user)
    uid = str(user["_id"])
    if not _conv_ok(body.conv_id, uid, members):
        raise HTTPException(403, "Conversation non autorisée")
    card = None
    if body.patient_card:
        did = (await db.doctors.find_one({"user_id": owner}, {"id": 1}) or {}).get("id")
        a = await db.appointments.find_one({"id": body.patient_card.appointment_id, "doctor_id": did}, {"_id": 0})
        if not a:
            raise HTTPException(404, "Rendez-vous introuvable")
        card = {"appointment_id": a["id"], "patient_id": a.get("patient_id"), "name": _abbr(a.get("patient_name")),
                "time": a.get("start_time"), "status": a.get("status")}
    if not body.text.strip() and not card:
        raise HTTPException(422, "Message vide")
    msg = {"id": str(uuid.uuid4()), "owner_id": owner, "conv_id": body.conv_id, "from_id": uid, "from_name": user.get("name"),
           "text": body.text.strip(), "patient_card": card, "read_by": [], "emailed": False, "created_at": _now()}
    await db.messages.insert_one(dict(msg))
    recipients = [m["id"] for m in members if m["id"] != uid and (body.conv_id == "cabinet" or m["id"] in body.conv_id.split(":"))]
    for r in recipients:
        role = next((m["role"] for m in members if m["id"] == r), "doctor")
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": r, "kind": "message", "title": f"Nouveau message de {user.get('name')}",
                                           "body": "Ouvrez la messagerie DocSoins pour le lire.", "link": "/caisse?tab=messages" if role == "secretary" else "/medecin?v=messages",
                                           "conv_id": body.conv_id, "read": False, "created_at": msg["created_at"]})
    return {**msg, "mine": True, "read": False}


async def email_unread() -> int:
    """Cron : e-mail si un message n'est pas lu après 15 min (sans le contenu du message)."""
    from mailer import deliver
    limit = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    sent = 0
    async for m in db.messages.find({"emailed": False, "created_at": {"$lte": limit}}, {"_id": 0}):
        await db.messages.update_one({"id": m["id"]}, {"$set": {"emailed": True}})
        try:
            _, members = await _team(await db.users.find_one({"_id": ObjectId(m["owner_id"])}))
        except HTTPException:
            continue
        for r in members:
            if r["id"] == m["from_id"] or r["id"] in (m.get("read_by") or []) or (m["conv_id"] != "cabinet" and r["id"] not in m["conv_id"].split(":")):
                continue
            u = await db.users.find_one({"_id": ObjectId(r["id"])})
            if u and u.get("email"):
                await deliver(u, "message", "Message non lu sur DocSoins", [f"Vous avez un message non lu de {m['from_name']} dans la messagerie DocSoins."],
                              link="/caisse?tab=messages" if r["role"] == "secretary" else "/medecin?v=messages", link_label="Ouvrir la messagerie", in_app=False)
                sent += 1
    return sent
