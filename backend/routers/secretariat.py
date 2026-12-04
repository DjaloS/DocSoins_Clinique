"""Secrétariat : demande d'activation, invitations (72 h), équipe du médecin, réglages admin et formules."""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from auth import hash_password, require_roles
from database import db
from mailer import deliver
from password_policy import check_password
from routers.audit import log_admin_action
from secretariat import secretariat_state, sync_owner, team_log
from subscription_lock import PLAN_FIELDS, PLANS, activate, get_plans

router = APIRouter(prefix="/api/v1/secretariat", tags=["secretariat"])
admin_router = APIRouter(prefix="/api/v1/admin", tags=["admin-secretariat"])
INVITE_HOURS = 72


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _member(u: dict) -> dict:
    status = "SUSPENDED" if u.get("account_status") == "SUSPENDED" else "SUSPENDED_PLAN" if u.get("team_suspended_at") else "ACTIVE"
    return {"id": str(u["_id"]), "name": u.get("name"), "email": u.get("email"), "status": status, "created_at": u.get("created_at")}


async def _team(owner_id: str) -> tuple[list, list]:
    members = await db.users.find({"role": "secretary", "team_owner_id": owner_id, "account_status": {"$ne": "REVOKED"}}).to_list(100)
    invites = await db.team_invites.find({"owner_id": owner_id, "status": "PENDING", "expires_at": {"$gt": _now().isoformat()}},
                                         {"_id": 0, "token_hash": 0}).sort("created_at", -1).to_list(100)
    return [_member(m) for m in members], invites


@router.get("/me")
async def my_team(user: dict = Depends(require_roles("doctor"))):
    uid = str(user["_id"])
    await sync_owner(uid)
    state = await secretariat_state(uid)
    members, invites = await _team(uid)
    log = await db.team_log.find({"owner_id": uid}, {"_id": 0}).sort("at", -1).to_list(30)
    req = await db.secretariat_requests.find_one({"owner_id": uid, "status": "PENDING"}, {"_id": 0})
    return {**state, "used": len(members) + len(invites), "members": members, "invites": invites, "log": log, "request": req}


@router.post("/request")
async def request_activation(user: dict = Depends(require_roles("doctor"))):
    uid = str(user["_id"])
    if await db.secretariat_requests.find_one({"owner_id": uid, "status": "PENDING"}):
        raise HTTPException(409, "Votre demande est déjà en cours de traitement")
    now = _now().isoformat()
    await db.secretariat_requests.insert_one({"id": str(uuid.uuid4()), "owner_id": uid, "doctor_name": user.get("name"), "status": "PENDING", "created_at": now})
    async for a in db.users.find({"role": "admin"}, {"_id": 1}):
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": str(a["_id"]), "kind": "info", "title": "Demande d'activation du secrétariat",
                                           "body": f"{user.get('name')} demande l'activation de l'option Secrétariat.", "link": "/admin?tab=secretariat", "read": False, "created_at": now})
    await team_log(uid, user.get("name", ""), "Demande d'activation de l'option Secrétariat envoyée")
    return {"status": "PENDING"}


class InviteIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr


@router.post("/invites")
async def invite(body: InviteIn, user: dict = Depends(require_roles("doctor"))):
    uid = str(user["_id"])
    state = await secretariat_state(uid)
    if not state["active"]:
        raise HTTPException(403, "L'option Secrétariat n'est pas active pour votre compte")
    members, invites = await _team(uid)
    if len(members) + len(invites) >= state["seats"]:
        raise HTTPException(409, f"Nombre maximal de secrétaires atteint ({state['seats']})")
    email = body.email.lower()
    if await db.users.find_one({"email": email}) or any(i["email"] == email for i in invites):
        raise HTTPException(400, "Cette adresse e-mail est déjà utilisée")
    token = secrets.token_urlsafe(32)
    inv = {"id": str(uuid.uuid4()), "owner_id": uid, "name": body.name.strip(), "email": email, "status": "PENDING", "token_hash": _hash(token),
           "created_at": _now().isoformat(), "expires_at": (_now() + timedelta(hours=INVITE_HOURS)).isoformat()}
    await db.team_invites.insert_one(dict(inv))
    link = f"{os.environ['FRONTEND_URL'].rstrip('/')}/invitation/{token}"
    sent = await deliver(None, "info", "Invitation à rejoindre un secrétariat",
                         [f"Bonjour {inv['name']},", f"{user.get('name')} vous invite à rejoindre son secrétariat sur DocSoins.",
                          "Créez votre mot de passe avec le bouton ci-dessous. Ce lien est valable 72 heures."],
                         link=link, link_label="Créer mon mot de passe", email=email, in_app=False)
    await team_log(uid, user.get("name", ""), f"Invitation envoyée à {inv['name']} ({email})")
    inv.pop("token_hash")
    inv.pop("_id", None)
    return {**inv, "email_status": sent}


@router.delete("/invites/{invite_id}")
async def cancel_invite(invite_id: str, user: dict = Depends(require_roles("doctor"))):
    uid = str(user["_id"])
    inv = await db.team_invites.find_one_and_update({"id": invite_id, "owner_id": uid, "status": "PENDING"}, {"$set": {"status": "CANCELLED"}})
    if not inv:
        raise HTTPException(404, "Invitation introuvable")
    await team_log(uid, user.get("name", ""), f"Invitation de {inv['name']} annulée")
    return {"status": "CANCELLED"}


ACTIONS = {"suspend": ({"account_status": "SUSPENDED"}, "Accès suspendu"), "resume": ({"account_status": "ACTIVE"}, "Accès rétabli"),
           "remove": ({"account_status": "REVOKED", "removed_at": None}, "Accès retiré")}


@router.post("/members/{member_id}/{action}")
async def member_action(member_id: str, action: str, user: dict = Depends(require_roles("doctor"))):
    uid = str(user["_id"])
    if action not in ACTIONS or not ObjectId.is_valid(member_id):
        raise HTTPException(404, "Action inconnue")
    m = await db.users.find_one({"_id": ObjectId(member_id), "role": "secretary", "team_owner_id": uid, "account_status": {"$ne": "REVOKED"}})
    if not m:
        raise HTTPException(404, "Secrétaire introuvable")
    updates, label = ACTIONS[action]
    updates = {k: v or _now().isoformat() for k, v in updates.items()}
    await db.users.update_one({"_id": m["_id"]}, {"$set": updates, **({"$inc": {"token_version": 1}} if action != "resume" else {})})
    await team_log(uid, user.get("name", ""), f"{label} : {m.get('name')}")
    return _member({**m, **updates})


@router.get("/invite/{token}")
async def invite_info(token: str):
    inv = await db.team_invites.find_one({"token_hash": _hash(token)})
    if not inv or inv["status"] != "PENDING":
        raise HTTPException(404, "Invitation introuvable ou déjà utilisée")
    doctor = await db.users.find_one({"_id": ObjectId(inv["owner_id"])}, {"name": 1})
    return {"name": inv["name"], "email": inv["email"], "doctor_name": (doctor or {}).get("name"),
            "expired": inv["expires_at"] <= _now().isoformat(), "expires_at": inv["expires_at"]}


class AcceptIn(BaseModel):
    password: str = Field(min_length=1)


async def _owner_clinic(owner_id: str) -> str:
    doc = await db.doctors.find_one({"user_id": owner_id}, {"_id": 0, "id": 1, "clinic_id": 1, "name": 1, "district": 1})
    if not doc:
        raise HTTPException(409, "Profil du médecin introuvable")
    if doc.get("clinic_id"):
        return doc["clinic_id"]
    cid = str(uuid.uuid4())
    await db.clinics.insert_one({"id": cid, "name": f"Cabinet {doc.get('name', '')}".strip(), "quartier": doc.get("district") or "", "commune": "",
                                 "ville": "Conakry", "phone": "", "email": "", "approval_number": "", "created_at": _now().isoformat()})
    await db.doctors.update_one({"id": doc["id"]}, {"$set": {"clinic_id": cid}})
    return cid


@router.post("/invite/{token}/accept")
async def accept(token: str, body: AcceptIn):
    check_password(body.password)
    inv = await db.team_invites.find_one({"token_hash": _hash(token), "status": "PENDING", "expires_at": {"$gt": _now().isoformat()}})
    if not inv:
        raise HTTPException(400, "Invitation expirée ou déjà utilisée. Demandez une nouvelle invitation au médecin.")
    if await db.users.find_one({"email": inv["email"]}):
        raise HTTPException(400, "Cette adresse e-mail est déjà utilisée")
    if not (await secretariat_state(inv["owner_id"]))["active"]:
        raise HTTPException(403, "L'option Secrétariat de ce cabinet n'est plus active")
    claimed = await db.team_invites.find_one_and_update({"_id": inv["_id"], "status": "PENDING"}, {"$set": {"status": "ACCEPTED", "accepted_at": _now().isoformat()}})
    if not claimed:
        raise HTTPException(400, "Invitation déjà utilisée")
    await db.users.insert_one({"email": inv["email"], "password_hash": hash_password(body.password), "name": inv["name"], "role": "secretary",
                               "phone": None, "clinic_id": await _owner_clinic(inv["owner_id"]), "team_owner_id": inv["owner_id"],
                               "account_status": "ACTIVE", "token_version": 0, "created_at": _now().isoformat()})
    await team_log(inv["owner_id"], inv["name"], "Invitation acceptée, compte secrétaire créé")
    return {"message": "Compte créé. Connectez-vous avec votre e-mail et votre mot de passe.", "email": inv["email"]}


# ----------------------------- Admin -----------------------------
@admin_router.get("/secretariat")
async def admin_list(user: dict = Depends(require_roles("admin"))):
    docs = await db.doctors.find({"user_id": {"$ne": None}}, {"_id": 0, "id": 1, "user_id": 1, "name": 1, "specialty": 1}).sort("name", 1).to_list(500)
    pending = {r["owner_id"]: r for r in await db.secretariat_requests.find({"status": "PENDING"}, {"_id": 0}).to_list(500)}
    out = []
    for d in docs:
        st = await secretariat_state(d["user_id"])
        members, invites = await _team(d["user_id"])
        out.append({**d, **st, "used": len(members) + len(invites), "request": pending.get(d["user_id"])})
    return {"items": out}


class OptionIn(BaseModel):
    enabled: bool
    seats: int = Field(ge=1, le=50)
    start_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@admin_router.put("/secretariat/{owner_id}")
async def admin_set(owner_id: str, body: OptionIn, user: dict = Depends(require_roles("admin"))):
    if not await db.doctors.find_one({"user_id": owner_id}):
        raise HTTPException(404, "Médecin introuvable")
    if body.start_date and body.end_date and body.start_date > body.end_date:
        raise HTTPException(400, "La date de fin doit suivre la date de début")
    await db.secretariat_options.update_one({"owner_id": owner_id}, {"$set": {**body.model_dump(), "owner_id": owner_id, "updated_at": _now().isoformat(),
                                                                              "updated_by": str(user["_id"])}}, upsert=True)
    if body.enabled:
        await db.secretariat_requests.update_many({"owner_id": owner_id, "status": "PENDING"}, {"$set": {"status": "DONE", "done_at": _now().isoformat()}})
    await team_log(owner_id, "Administrateur", f"Option Secrétariat {'activée' if body.enabled else 'désactivée'} ({body.seats} place(s))")
    await log_admin_action(str(user["_id"]), "SECRETARIAT_OPTION", owner_id, f"Secrétariat {'activé' if body.enabled else 'désactivé'}, {body.seats} place(s)")
    await sync_owner(owner_id)
    return await secretariat_state(owner_id)


@admin_router.get("/plans")
async def admin_plans(user: dict = Depends(require_roles("admin"))):
    return {"items": [{"id": k, **v} for k, v in (await get_plans()).items()]}


class PlanIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field(max_length=160)
    price_gnf: int = Field(ge=0)
    practitioners: int = Field(ge=1, le=500)
    secretariat: str = Field(pattern="^(included|addon|none)$")
    secretary_seats: int = Field(ge=0, le=100)
    addon_price_gnf: int = Field(ge=0)
    ai_quota: int = Field(ge=0)
    clinic_access: bool = False


@admin_router.put("/plans/{plan_id}")
async def admin_set_plan(plan_id: str, body: PlanIn, user: dict = Depends(require_roles("admin"))):
    if plan_id not in PLANS:
        raise HTTPException(404, "Formule inconnue")
    data = {k: v for k, v in body.model_dump().items() if k in PLAN_FIELDS}
    await db.plan_settings.update_one({"_id": "plans"}, {"$set": {plan_id: data}}, upsert=True)
    await log_admin_action(str(user["_id"]), "PLAN_UPDATE", plan_id, f"Formule {data['name']} : {data['price_gnf']} GNF/mois")
    return {"id": plan_id, **(await get_plans())[plan_id]}


MANUAL_METHODS = {"CASH": "Espèces", "ORANGE_MONEY": "Orange Money", "MTN_MOMO": "MTN Mobile Money", "TRANSFER": "Virement"}


class ManualIn(BaseModel):
    doctor_user_id: str
    plan_name: str = Field(pattern="^(INDEPENDANT|CABINET|CLINIQUE)$")
    months: int = Field(ge=1, le=12)
    amount_gnf: int = Field(ge=0)
    method: str = Field(pattern="^(CASH|ORANGE_MONEY|MTN_MOMO|TRANSFER)$")
    note: str = Field(default="", max_length=200)
    clinic_name: str | None = Field(default=None, max_length=120)
    clinic_address: str | None = Field(default=None, max_length=200)
    clinic_city: str | None = Field(default=None, max_length=80)


@admin_router.get("/subscriptions/manual")
async def manual_list(user: dict = Depends(require_roles("admin"))):
    items = await db.subscription_payments.find({"provider": "MANUAL"}, {"_id": 0}).sort("created_at", -1).to_list(20)
    return {"items": items}


@admin_router.post("/subscriptions/manual")
async def manual_activate(body: ManualIn, user: dict = Depends(require_roles("admin"))):
    doctor = await db.users.find_one({"_id": ObjectId(body.doctor_user_id), "role": "doctor"}) if ObjectId.is_valid(body.doctor_user_id) else None
    if not doctor:
        raise HTTPException(404, "Médecin introuvable")
    plan = (await get_plans())[body.plan_name]
    clinic = None
    if plan.get("clinic_access"):
        owned = await db.clinic_tenants.find_one({"owner_user_id": body.doctor_user_id}, {"_id": 1})
        if not owned and (len((body.clinic_name or "").strip()) < 2 or len((body.clinic_city or "").strip()) < 2):
            raise HTTPException(400, "Formule Clinique : indiquez le nom et la ville de la clinique.")
        clinic = {"name": body.clinic_name, "address": body.clinic_address, "city": body.clinic_city}
    sub = await activate(body.doctor_user_id, body.plan_name, body.months, clinic)
    now = _now()
    ref = f"REC-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    pay = {"id": str(uuid.uuid4()), "reference": ref, "user_id": body.doctor_user_id, "doctor_name": doctor.get("name"), "plan_name": body.plan_name,
           "months": body.months, "amount_gnf": body.amount_gnf, "method": body.method, "note": body.note, "provider": "MANUAL", "status": "SUCCESSFUL",
           "created_at": now.isoformat(), "paid_at": now.isoformat(), "recorded_by": str(user["_id"]), "expires_at": sub["expires_at"]}
    await db.subscription_payments.insert_one(dict(pay))
    amount = f"{body.amount_gnf:,}".replace(",", " ")
    end = datetime.fromisoformat(sub["expires_at"]).strftime("%d/%m/%Y")
    pay["email_status"] = await deliver(doctor, "receipt", "Reçu de paiement de votre forfait",
                                        [f"Reçu n° {ref} du {now.strftime('%d/%m/%Y')}.", f"Formule : {plan['name']}, {body.months} mois.",
                                         f"Montant reçu : {amount} GNF ({MANUAL_METHODS[body.method]}).", f"Votre forfait est actif jusqu'au {end}.",
                                         "Merci de votre confiance."],
                                        link=f"{os.environ['FRONTEND_URL'].rstrip('/')}/medecin?v=forfait", link_label="Voir mon forfait")
    await log_admin_action(str(user["_id"]), "PLAN_UPDATE", body.doctor_user_id, f"Activation manuelle {plan['name']} {body.months} mois, {amount} GNF ({MANUAL_METHODS[body.method]}), reçu {ref}")
    await sync_owner(body.doctor_user_id)
    pay.pop("_id", None)
    return pay

