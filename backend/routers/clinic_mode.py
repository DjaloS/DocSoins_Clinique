"""DocSoins Clinique (A1a) : cliniques multi-locataires, modules, équipe, droits et journal. Derrière l'interrupteur global."""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from auth import get_current_user, hash_password, require_roles
from clinic_permissions import (DEFAULT_DELEGATION, DEFAULT_SEATS, DELEGATIONS, LOCKED_MODULES, MODULES, ROLE_LABELS, ROLES, SEAT_KEYS, SEAT_LABELS,
                                SERVICES_TEAM, can, delegated, denial, menus_for, modules_of, seats_of_roles, service_of)
from database import db
from demo import ATLA_CLINIC_ID, demo_enabled
from mailer import deliver
from password_policy import check_password
from routers.audit import log_admin_action
from settings_store import get_settings

router = APIRouter(prefix="/api/clinic", tags=["clinic"])
admin_router = APIRouter(prefix="/api/admin/clinic-mode", tags=["clinic-admin"])
invite_router = APIRouter(prefix="/api/clinic-invite", tags=["clinic-invite"])

INVITE_HOURS = 168
OFF_MSG = "Le mode Clinique n'est pas activé."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def mode_enabled() -> bool:
    return bool((await get_settings()).get("clinic_mode_enabled"))


async def is_clinic_doctor(user_id: str) -> bool:
    """Médecin membre actif d'une clinique (mode clinique) : aucun montant ne lui est renvoyé."""
    return await mode_enabled() and bool(await db.clinic_members.find_one({"user_id": user_id, "status": "ACTIVE", "roles": "medecin"}, {"_id": 1}))


GRACE_DAYS = 7
NO_SUB = "Cette clinique n'a pas d'abonnement Clinique actif. Le directeur peut souscrire la formule Clinique depuis la page Abonnement."
READ_ONLY = "Abonnement Clinique expiré : la clinique est en lecture seule. Rien n'est supprimé ; renouvelez la formule Clinique pour reprendre."


async def billing_state(clinic: dict) -> dict:
    """active / grace (7 jours, tout reste utilisable) / read_only / none. Démo et pilote en cours = actif."""
    from subscription_lock import get_plans
    b = clinic.get("billing") or {}
    now = _now()
    if clinic.get("is_demo") or b.get("mode") == "demo":
        return {"state": "active", "mode": "demo"}
    if b.get("mode") == "pilot" and not b.get("pilot_until"):
        return {"state": "active", "mode": "pilot"}
    ends = []
    if b.get("mode") == "pilot":
        ends.append((datetime.fromisoformat(b["pilot_until"]), "pilot"))
    if b.get("trial_until"):
        ends.append((datetime.fromisoformat(b["trial_until"]), "trial"))
    sub = await db.subscriptions.find_one({"user_id": clinic.get("owner_user_id")}, {"_id": 0}) if clinic.get("owner_user_id") else None
    if sub and (await get_plans()).get(sub.get("plan_name"), {}).get("clinic_access") and sub.get("status") != "SUSPENDED":
        ends.append((datetime.fromisoformat(sub["expires_at"]), "subscription"))
    if not ends:
        return {"state": "none", "mode": b.get("mode") or "subscription"}
    end, mode = max(ends)
    if now < end:
        return {"state": "active", "mode": mode, "until": end.isoformat(), "days_left": (end - now).days}
    if now < end + timedelta(days=GRACE_DAYS):
        return {"state": "grace", "mode": mode, "until": (end + timedelta(days=GRACE_DAYS)).isoformat(), "ended": end.isoformat()}
    return {"state": "read_only", "mode": mode, "ended": end.isoformat()}


async def seats_used(clinic_id: str, member_id: str | None = None, invite_id: str | None = None) -> dict:
    """Places occupées : comptes actifs + invitations en attente (un compte multi-rôle occupe une place par service)."""
    used = dict.fromkeys(SEAT_KEYS, 0)
    rows = await db.clinic_members.find({"clinic_id": clinic_id, "status": "ACTIVE", "id": {"$ne": member_id}}, {"roles": 1}).to_list(1000)
    rows += await db.clinic_invites.find({"clinic_id": clinic_id, "status": "PENDING", "id": {"$ne": invite_id},
                                         "expires_at": {"$gt": _now().isoformat()}}, {"roles": 1}).to_list(500)
    for x in rows:
        for k in seats_of_roles(x.get("roles") or []):
            used[k] += 1
    return used


async def seats_of(clinic: dict) -> dict:
    """Nombres autorisés. Première lecture : valeurs par défaut, montées au nombre actuel si la clinique le dépasse déjà."""
    s = clinic.get("seats")
    if s is None:
        used = await seats_used(clinic["id"])
        s = {k: max(DEFAULT_SEATS[k], used[k]) for k in SEAT_KEYS}
        await db.clinic_tenants.update_one({"id": clinic["id"], "seats": {"$exists": False}}, {"$set": {"seats": s}})
        clinic["seats"] = s
    return {**DEFAULT_SEATS, **s}


async def assert_seat(clinic: dict, roles: list[str], member_id: str | None = None, invite_id: str | None = None) -> None:
    limits, used = await seats_of(clinic), await seats_used(clinic["id"], member_id, invite_id)
    for k in seats_of_roles(roles):
        if used[k] >= limits[k]:
            raise HTTPException(409, {"code": "SEAT_FULL", "service": k, "message":
                                      f"{SEAT_LABELS[k]} complet : {used[k]} place(s) sur {limits[k]} déjà prise(s). "
                                      "Demandez une augmentation à DocSoins."})


async def assert_one_lead(clinic_id: str, service: str | None, member_id: str | None = None, invite_id: str | None = None) -> None:
    """Un seul responsable actif (ou invité) par service."""
    if service not in SERVICES_TEAM:
        raise HTTPException(400, "Le niveau responsable concerne un service.")
    m = await db.clinic_members.find_one({"clinic_id": clinic_id, "status": "ACTIVE", "level": "responsable", "service": service, "id": {"$ne": member_id}}, {"name": 1})
    i = None if m else await db.clinic_invites.find_one({"clinic_id": clinic_id, "status": "PENDING", "level": "responsable", "service": service,
                                                        "id": {"$ne": invite_id}, "expires_at": {"$gt": _now().isoformat()}}, {"name": 1})
    if m or i:
        raise HTTPException(409, f"{SEAT_LABELS[service]} a déjà un responsable ({(m or i)['name']}). Passez-le d'abord en agent.")


async def trial_days() -> int:
    return int((await get_settings()).get("clinic_trial_days") or 60)


def _trial_billing(days: int) -> dict:
    return {"mode": "trial", "trial_until": (_now() + timedelta(days=days)).isoformat()}


async def ensure_owner_clinic(user_id: str, info: dict | None = None, billing: dict | None = None) -> str:
    """Crée la clinique du compte qui paie (directeur + administratrice + médecin), une seule fois ; sinon la reprend."""
    c = await db.clinic_tenants.find_one({"owner_user_id": user_id}, {"_id": 0, "id": 1, "billing": 1})
    if c:
        if not billing and (c.get("billing") or {}).get("mode") == "trial":
            await db.clinic_tenants.update_one({"id": c["id"]}, {"$set": {"billing.mode": "subscription"}})
        return c["id"]
    info = info or {}
    u = await db.users.find_one({"_id": ObjectId(user_id)}, {"name": 1, "email": 1}) or {}
    d = await db.doctors.find_one({"user_id": user_id}, {"_id": 0, "clinic_id": 1, "city": 1, "address": 1}) or {}
    c = {"id": str(uuid.uuid4()), "name": (info.get("name") or f"Clinique de {u.get('name') or 'DocSoins'}").strip()[:120],
         "address": (info.get("address") or d.get("address") or "").strip()[:200], "city": (info.get("city") or d.get("city") or "Conakry").strip()[:80],
         "country": "Guinée", "timezone": "Africa/Conakry", "phone": "", "status": "ACTIVE", "modules": {}, "options": {},
         "created_by": user_id, "owner_user_id": user_id, "cabinet_clinic_id": d.get("clinic_id"), "billing": billing or {"mode": "subscription"},
         "created_at": _now().isoformat()}
    await db.clinic_tenants.insert_one(dict(c))
    from clinic_catalogs import ensure_catalogs
    await ensure_catalogs(c["id"])
    await db.clinic_members.insert_one({"id": str(uuid.uuid4()), "clinic_id": c["id"], "user_id": user_id, "name": u.get("name"), "email": u.get("email"),
                                        "roles": ["directeur", "administratrice", "medecin"], "status": "ACTIVE", "created_at": _now().isoformat()})
    await audit(c["id"], u or None, ["directeur"], "Clinique créée par souscription", c["name"])
    return c["id"]


async def ensure_indexes() -> None:
    await db.clinic_tenants.update_many({"billing": {"$exists": False}}, {"$set": {"billing": {"mode": "pilot", "pilot_until": None, "migrated": True}}})
    await db.clinic_tenants.create_index("id", unique=True)
    await db.clinic_members.create_index([("clinic_id", 1), ("user_id", 1)], unique=True)
    await db.clinic_audit.create_index([("clinic_id", 1), ("at", -1)])
    await db.clinic_invites.create_index("token_hash", unique=True)
    async for m in db.clinic_members.find({"level": {"$exists": False}}, {"id": 1, "roles": 1, "service_level": 1, "can_validate_lab": 1}):
        svc = service_of(m)
        lvl = "responsable" if m.get("service_level") == "responsable" or (svc == "laboratoire" and m.get("can_validate_lab")) else "agent"
        await db.clinic_members.update_one({"id": m["id"]}, {"$set": {"service": svc, "level": lvl if svc else None,
                                                                     "function": SERVICES_TEAM[svc][3][0] if svc else None}})


class ClinicRepo:
    """Accès aux collections clinique : clinic_id du principal injecté dans chaque requête."""

    def __init__(self, clinic_id: str):
        self.cid = clinic_id

    def _q(self, q: dict | None) -> dict:
        return {**(q or {}), "clinic_id": self.cid}

    def find(self, coll: str, q: dict | None = None, proj: dict | None = None):
        return db[coll].find(self._q(q), {"_id": 0, **(proj or {})})

    async def find_one(self, coll: str, q: dict, proj: dict | None = None):
        return await db[coll].find_one(self._q(q), {"_id": 0, **(proj or {})})

    async def insert(self, coll: str, doc: dict) -> dict:
        doc = {**doc, "clinic_id": self.cid}
        await db[coll].insert_one(dict(doc))
        doc.pop("_id", None)
        return doc

    async def update(self, coll: str, q: dict, update: dict):
        return await db[coll].find_one_and_update(self._q(q), update, projection={"_id": 0}, return_document=True)

    async def count(self, coll: str, q: dict | None = None) -> int:
        return await db[coll].count_documents(self._q(q))


async def audit(clinic_id: str, user: dict | None, roles: list[str], action: str, target: str = "") -> None:
    """Journal en insertion seule (aucune route de modification ni de suppression)."""
    await db.clinic_audit.insert_one({"id": str(uuid.uuid4()), "clinic_id": clinic_id, "user_id": str(user["_id"]) if user else None,
                                      "user_name": (user or {}).get("name") or "Administration DocSoins",
                                      "roles": roles, "action": action, "target": target, "at": _now().isoformat()})


async def _memberships(uid: str) -> list[dict]:
    q = {"user_id": uid, "status": "ACTIVE"}
    if not demo_enabled(None):
        q["clinic_id"] = {"$ne": ATLA_CLINIC_ID}  # démo DEMO-ATLA masquée hors aperçu
    return await db.clinic_members.find(q, {"_id": 0}).to_list(50)


async def _principal(user: dict) -> dict:
    if not await mode_enabled():
        raise HTTPException(404, OFF_MSG)
    uid = str(user["_id"])
    members = await _memberships(uid)
    if not members:
        raise HTTPException(403, "Vous n'êtes membre d'aucune clinique.")
    m = next((x for x in members if x["clinic_id"] == user.get("active_clinic_id")), members[0])
    clinic = await db.clinic_tenants.find_one({"id": m["clinic_id"], "status": "ACTIVE"}, {"_id": 0})
    if not clinic:
        raise HTTPException(403, "Cette clinique n'est pas active.")
    bill = await billing_state(clinic)
    if bill["state"] == "none":
        raise HTTPException(403, NO_SUB)
    return {"user": user, "user_id": uid, "clinic_id": clinic["id"], "clinic": clinic, "roles": m["roles"], "billing": bill,
            "member_id": m["id"], "member": m, "modules": modules_of(clinic), "extra": delegated(m["roles"], clinic), "repo": ClinicRepo(clinic["id"])}


def clinic_access(resource: str | None = None, action: str = "r"):
    """Dépendance unique : interrupteur, clinique active, puis matrice rôle x ressource."""
    async def dep(request: Request, user: dict = Depends(get_current_user)) -> dict:
        p = await _principal(user)
        if p["billing"]["state"] == "read_only" and request.method not in ("GET", "HEAD"):
            raise HTTPException(403, READ_ONLY)
        if resource:
            msg = denial(p["roles"], p["modules"], resource, action, p["extra"])
            if msg:
                await audit(p["clinic_id"], user, p["roles"], "Accès refusé", resource)
                raise HTTPException(403, msg)
        return p
    return dep


def _tz_ok(tz: str) -> str:
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(400, "Fuseau horaire inconnu.")
    return tz


def _public_clinic(c: dict) -> dict:
    return {k: c.get(k) for k in ("id", "name", "address", "city", "district", "country", "timezone", "phone", "status", "created_at")}


def _member_out(m: dict) -> dict:
    svc = service_of(m)
    return {**{k: m.get(k) for k in ("id", "user_id", "name", "email", "phone", "roles", "status", "created_at", "specialty", "function", "level")},
            "service": svc, "service_label": SEAT_LABELS.get(svc) if svc else "Direction",
            "has_signature": bool(m.get("signature_png")), "can_validate_lab": bool(m.get("can_validate_lab"))}


async def mail_invite(clinic: dict, inv: dict, token: str) -> str:
    link = f"{os.environ['FRONTEND_URL'].rstrip('/')}/clinique/invitation/{token}"
    labels = inv.get("function") or ", ".join(ROLE_LABELS[r] for r in inv["roles"])
    return await deliver(None, "info", f"Invitation à rejoindre {clinic['name']} sur DocSoins",
                         [f"Bonjour {inv['name']},", f"Vous êtes invité(e) à rejoindre l'équipe de {clinic['name']} sur DocSoins ({labels}).",
                          "Ouvrez le lien ci-dessous pour choisir votre mot de passe et activer votre compte. Il est valable 7 jours."],
                         link=link, link_label="Accepter l'invitation", email=inv["email"], in_app=False)


async def _send_invite(clinic: dict, email: str, name: str, roles: list[str], by: dict | None, extra: dict | None = None) -> dict:
    email = email.strip().lower()
    if await db.users.find_one({"email": email, "role": "admin"}, {"_id": 1}):
        raise HTTPException(400, "Un compte d'administration DocSoins ne peut pas rejoindre une clinique.")
    existing = await db.users.find_one({"email": email}, {"_id": 1})
    if existing and await db.clinic_members.find_one({"clinic_id": clinic["id"], "user_id": str(existing["_id"])}, {"_id": 1}):
        raise HTTPException(409, "Cette personne fait déjà partie de l'équipe.")
    if await db.clinic_invites.find_one({"clinic_id": clinic["id"], "email": email, "status": "PENDING",
                                         "expires_at": {"$gt": _now().isoformat()}}, {"_id": 1}):
        raise HTTPException(409, "Une invitation est déjà en attente pour cette adresse.")
    token = secrets.token_urlsafe(32)
    inv = {"id": str(uuid.uuid4()), "clinic_id": clinic["id"], "email": email, "name": name.strip(), "roles": roles,
           "status": "PENDING", "token_hash": _hash(token), "invited_by": str(by["_id"]) if by else None,
           "created_at": _now().isoformat(), "expires_at": (_now() + timedelta(hours=INVITE_HOURS)).isoformat(), **(extra or {})}
    await db.clinic_invites.insert_one(dict(inv))
    status = await mail_invite(clinic, inv, token)
    inv.pop("token_hash")
    inv.pop("_id", None)
    return {**inv, "email_status": status}


# ---------- Administration DocSoins ----------

def _admin(user: dict = Depends(require_roles("admin"))) -> dict:
    return user


class ModeIn(BaseModel):
    enabled: bool


class ClinicIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    address: str = Field(default="", max_length=200)
    city: str = Field(min_length=2, max_length=80)
    country: str = Field(default="Guinée", max_length=60)
    timezone: str = Field(default="Africa/Conakry", max_length=60)
    phone: str = Field(default="", max_length=30)


class AdminClinicIn(ClinicIn):
    director_name: str = Field(default="", max_length=120)
    director_email: str = Field(default="", max_length=200)
    mode: str = Field(default="pilot", pattern="^(trial|pilot|subscription)$")
    pilot_until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class InviteIn(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    name: str = Field(min_length=2, max_length=80)
    roles: list[str] = Field(default_factory=list)
    phone: str = Field(default="", max_length=30)
    service: str | None = None
    function: str | None = Field(default=None, max_length=60)
    level: str = Field(default="agent", pattern="^(agent|responsable)$")


@admin_router.get("")
async def admin_state(user: dict = Depends(_admin)):
    clinics = await db.clinic_tenants.find({} if demo_enabled(None) else {"id": {"$ne": ATLA_CLINIC_ID}}, {"_id": 0}).sort("created_at", -1).to_list(500)
    for c in clinics:
        c["members"] = await db.clinic_members.count_documents({"clinic_id": c["id"], "status": "ACTIVE"})
        c["pending_invites"] = await db.clinic_invites.count_documents({"clinic_id": c["id"], "status": "PENDING", "expires_at": {"$gt": _now().isoformat()}})
        c["seats_out"] = {"limits": await seats_of(c), "used": await seats_used(c["id"])}
    return {"enabled": await mode_enabled(), "seat_labels": SEAT_LABELS, "seat_keys": list(SEAT_KEYS),
            "clinics": [{**_public_clinic(c), "members": c["members"], "pending_invites": c["pending_invites"], "seats": c["seats_out"],
                                                          "billing": {**(c.get("billing") or {}), **(await billing_state(c))}, "owner_user_id": c.get("owner_user_id")} for c in clinics]}


class BillingIn(BaseModel):
    mode: str = Field(pattern="^(pilot|subscription)$")
    pilot_until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@admin_router.put("/clinics/{clinic_id}/billing")
async def admin_billing(clinic_id: str, body: BillingIn, user: dict = Depends(_admin)):
    """Statut pilote activé à la main (sans paiement, date de fin facultative) ou retour à l'abonnement."""
    until = f"{body.pilot_until}T23:59:59+00:00" if body.mode == "pilot" and body.pilot_until else None
    res = await db.clinic_tenants.update_one({"id": clinic_id}, {"$set": {"billing.mode": body.mode, "billing.pilot_until": until}})
    if not res.matched_count:
        raise HTTPException(404, "Clinique introuvable.")
    label = f"Pilote{' jusqu' + chr(39) + 'au ' + body.pilot_until if until else ' sans date de fin'}" if body.mode == "pilot" else "Abonnement"
    await log_admin_action(str(user["_id"]), "CLINIC_BILLING", clinic_id, label)
    await audit(clinic_id, None, [], "Statut de facturation modifié", label)
    return {"ok": True, "billing": await billing_state(await db.clinic_tenants.find_one({"id": clinic_id}, {"_id": 0}))}


@admin_router.put("")
async def admin_toggle(body: ModeIn, user: dict = Depends(_admin)):
    await get_settings()
    await db.app_settings.update_one({"_id": "global"}, {"$set": {"clinic_mode_enabled": body.enabled}})
    await log_admin_action(str(user["_id"]), "CLINIC_MODE", None, f"Mode Clinique {'activé' if body.enabled else 'désactivé'}")
    return {"enabled": body.enabled}


@admin_router.post("/clinics")
async def admin_create(body: AdminClinicIn, user: dict = Depends(_admin)):
    email = body.director_email.strip().lower()
    if email and ("@" not in email or len(body.director_name.strip()) < 2):
        raise HTTPException(400, "Indiquez le nom et l'e-mail du directeur.")
    billing = _trial_billing(await trial_days()) if body.mode == "trial" else {"mode": "subscription"} if body.mode == "subscription" \
        else {"mode": "pilot", "pilot_until": f"{body.pilot_until}T23:59:59+00:00" if body.pilot_until else None}
    c = {"id": str(uuid.uuid4()), "name": body.name.strip(), "address": body.address.strip(), "city": body.city.strip(),
         "country": body.country.strip() or "Guinée", "timezone": _tz_ok(body.timezone), "phone": body.phone.strip(),
         "status": "ACTIVE", "modules": {}, "options": {}, "created_by": str(user["_id"]), "billing": billing,
         "created_at": _now().isoformat()}
    await db.clinic_tenants.insert_one(dict(c))
    from clinic_catalogs import ensure_catalogs
    await ensure_catalogs(c["id"])
    mode_label = {"trial": "essai", "pilot": "pilote", "subscription": "abonnement payant"}[body.mode]
    await log_admin_action(str(user["_id"]), "CLINIC_CREATE", c["id"], f"Clinique créée : {c['name']} ({mode_label})")
    await audit(c["id"], None, [], "Clinique créée", f"{c['name']} ({mode_label})")
    out = _public_clinic(c)
    if email:
        inv = await _send_invite(c, email, body.director_name, ["directeur", "administratrice"], None)
        await log_admin_action(str(user["_id"]), "CLINIC_INVITE", c["id"], f"Directeur invité : {inv['email']}")
        await audit(c["id"], None, [], "Invitation du directeur envoyée", inv["email"])
        out["invite"] = inv
    return out


@admin_router.post("/clinics/{clinic_id}/director")
async def admin_invite_director(clinic_id: str, body: InviteIn, user: dict = Depends(_admin)):
    clinic = await db.clinic_tenants.find_one({"id": clinic_id}, {"_id": 0})
    if not clinic:
        raise HTTPException(404, "Clinique introuvable.")
    if await db.clinic_members.count_documents({"clinic_id": clinic_id}) or await db.clinic_invites.count_documents(
            {"clinic_id": clinic_id, "status": "PENDING", "expires_at": {"$gt": _now().isoformat()}}):
        raise HTTPException(409, "Cette clinique a déjà un directeur ou une invitation en attente.")
    inv = await _send_invite(clinic, body.email, body.name, ["directeur", "administratrice"], None)
    await log_admin_action(str(user["_id"]), "CLINIC_INVITE", clinic_id, f"Directeur invité : {inv['email']}")
    await audit(clinic_id, None, [], "Invitation du directeur envoyée", inv["email"])
    return inv


# ---------- Invitation (lien e-mail) ----------

class AcceptIn(BaseModel):
    password: str | None = None


async def _optional_user(request: Request) -> dict | None:
    try:
        return await get_current_user(request)
    except HTTPException:
        return None


@invite_router.get("/{token}")
async def invite_info(token: str):
    if not await mode_enabled():
        raise HTTPException(404, OFF_MSG)
    inv = await db.clinic_invites.find_one({"token_hash": _hash(token), "status": "PENDING"}, {"_id": 0})
    if not inv:
        raise HTTPException(404, "Invitation introuvable ou déjà utilisée.")
    clinic = await db.clinic_tenants.find_one({"id": inv["clinic_id"]}, {"_id": 0, "name": 1, "city": 1})
    has_account = bool(await db.users.find_one({"email": inv["email"]}, {"_id": 1}))
    return {"clinic_name": (clinic or {}).get("name"), "city": (clinic or {}).get("city"), "name": inv["name"], "email": inv["email"],
            "roles": [ROLE_LABELS[r] for r in inv["roles"]], "has_account": has_account,
            "expired": inv["expires_at"] <= _now().isoformat()}


@invite_router.post("/{token}/accept")
async def invite_accept(token: str, body: AcceptIn, request: Request):
    if not await mode_enabled():
        raise HTTPException(404, OFF_MSG)
    inv = await db.clinic_invites.find_one({"token_hash": _hash(token), "status": "PENDING", "expires_at": {"$gt": _now().isoformat()}})
    if not inv:
        raise HTTPException(400, "Invitation expirée ou déjà utilisée. Demandez une nouvelle invitation.")
    existing = await db.users.find_one({"email": inv["email"]})
    if existing:
        me = await _optional_user(request)
        if not me or me["_id"] != existing["_id"]:
            raise HTTPException(401, "Connectez-vous avec l'adresse invitée, puis rouvrez ce lien.")
    else:
        check_password(body.password or "")
    claimed = await db.clinic_invites.find_one_and_update({"_id": inv["_id"], "status": "PENDING"},
                                                          {"$set": {"status": "ACCEPTED", "accepted_at": _now().isoformat()}})
    if not claimed:
        raise HTTPException(400, "Invitation déjà utilisée.")
    if existing:
        uid = str(existing["_id"])
        user = existing
    else:
        res = await db.users.insert_one({"email": inv["email"], "password_hash": hash_password(body.password), "name": inv["name"],
                                         "role": "clinic", "phone": inv.get("phone") or None, "account_status": "ACTIVE", "token_version": 0,
                                         "active_clinic_id": inv["clinic_id"], "created_at": _now().isoformat()})
        uid = str(res.inserted_id)
        user = {"_id": res.inserted_id, "name": inv["name"]}
    m = {"id": str(uuid.uuid4()), "clinic_id": inv["clinic_id"], "user_id": uid, "name": user.get("name") or inv["name"],
         "email": inv["email"], "roles": inv["roles"], "status": "ACTIVE", "created_at": _now().isoformat(),
         **{k: inv.get(k) for k in ("phone", "service", "function", "level")},
         **({"can_validate_lab": inv.get("level") == "responsable"} if inv.get("service") == "laboratoire" else {})}
    await db.clinic_members.update_one({"clinic_id": inv["clinic_id"], "user_id": uid}, {"$setOnInsert": m}, upsert=True)
    if "directeur" in inv["roles"]:
        await db.clinic_tenants.update_one({"id": inv["clinic_id"], "owner_user_id": {"$in": [None, ""]}}, {"$set": {"owner_user_id": uid}})
    await audit(inv["clinic_id"], user, inv["roles"], "Invitation acceptée", inv["email"])
    return {"email": inv["email"], "has_account": bool(existing)}


# ---------- Espace clinique ----------

class TrialIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    address: str = Field(default="", max_length=200)
    city: str = Field(min_length=2, max_length=80)


async def trial_available(user: dict) -> bool:
    uid = str(user["_id"])
    return user.get("role") == "doctor" and not user.get("clinic_trial_used") and not await db.clinic_tenants.find_one({"owner_user_id": uid}, {"_id": 1})


@router.post("/trial")
async def start_trial(body: TrialIn, user: dict = Depends(require_roles("doctor"))):
    """Essai gratuit en libre-service : un seul par compte ; crée la clinique et rend le compte directeur."""
    if not await trial_available(user):
        raise HTTPException(409, "Vous avez déjà utilisé votre essai Clinique : activez la formule Clinique pour continuer.")
    claimed = await db.users.find_one_and_update({"_id": user["_id"], "clinic_trial_used": {"$ne": True}}, {"$set": {"clinic_trial_used": True}})
    if not claimed:
        raise HTTPException(409, "Essai déjà en cours de création.")
    days = await trial_days()
    cid = await ensure_owner_clinic(str(user["_id"]), body.model_dump(), _trial_billing(days))
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"active_clinic_id": cid}})
    await audit(cid, user, ["directeur"], "Essai Clinique démarré", f"{days} jours")
    return {"clinic_id": cid, "days": days, "clinic_mode": await mode_enabled()}

@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    if not await mode_enabled():
        return {"enabled": False}
    members = await _memberships(str(user["_id"]))
    clinics = []
    for m in members:
        c = await db.clinic_tenants.find_one({"id": m["clinic_id"], "status": "ACTIVE"}, {"_id": 0, "id": 1, "name": 1, "city": 1})
        if c:
            clinics.append({**c, "roles": m["roles"]})
    if not clinics:
        return {"enabled": True, "clinics": [], "clinic_access": False}
    try:
        p = await _principal(user)
    except HTTPException as e:
        return {"enabled": True, "clinics": [], "clinic_access": False, "reason": e.detail}
    m = p["member"]
    return {"enabled": True, "clinics": clinics, "clinic_access": True, "billing": p["billing"], "active": _public_clinic(p["clinic"]), "roles": p["roles"],
            "role_labels": [ROLE_LABELS[r] for r in p["roles"]], "modules": p["modules"], "menus": menus_for(p["roles"], p["modules"], p["extra"]),
            "level": m.get("level"), "service": service_of(m), "function": m.get("function"), "user_name": p["user"].get("name"), "nurse_tabs": m.get("nurse_tabs"),
            "can_lists": can(p["roles"], p["modules"], "catalogs", "w", p["extra"])}


class ActiveIn(BaseModel):
    clinic_id: str


@router.post("/active")
async def set_active(body: ActiveIn, user: dict = Depends(get_current_user)):
    if not await mode_enabled():
        raise HTTPException(404, OFF_MSG)
    if not await db.clinic_members.find_one({"clinic_id": body.clinic_id, "user_id": str(user["_id"]), "status": "ACTIVE"}, {"_id": 1}):
        raise HTTPException(404, "Clinique introuvable.")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"active_clinic_id": body.clinic_id}})
    p = await _principal({**user, "active_clinic_id": body.clinic_id})
    await audit(p["clinic_id"], user, p["roles"], "Clinique choisie")
    return {"clinic_id": body.clinic_id}


@router.get("/activity")
async def activity(p: dict = Depends(clinic_access("activity", "r"))):
    r = p["repo"]
    return {"members": await r.count("clinic_members", {"status": "ACTIVE"}),
            "pending_invites": await r.count("clinic_invites", {"status": "PENDING", "expires_at": {"$gt": _now().isoformat()}}),
            "actions_today": await r.count("clinic_audit", {"at": {"$gte": _now().strftime("%Y-%m-%d")}})}


@router.get("/team")
async def team(p: dict = Depends(clinic_access("team", "r"))):
    r = p["repo"]
    members = await r.find("clinic_members").sort("created_at", 1).to_list(500)
    invites = await r.find("clinic_invites", {"status": "PENDING", "expires_at": {"$gt": _now().isoformat()}}, {"token_hash": 0}).to_list(200)
    limits, used = await seats_of(p["clinic"]), await seats_used(p["clinic_id"])
    asks = {x["service"]: x for x in await r.find("clinic_seat_requests", {"status": "PENDING"}).to_list(20)}
    lead = {service_of(m): m["name"] for m in members if m.get("status") == "ACTIVE" and m.get("level") == "responsable"}
    services = [{"key": k, "label": v[0], "sub": v[1], "functions": v[3], "lead": lead.get(k), "used": used[k], "limit": limits[k],
                 "request": {"wanted": asks[k]["wanted"], "at": asks[k]["at"]} if k in asks else None} for k, v in SERVICES_TEAM.items()]
    return {"members": [_member_out(m) for m in members],
            "invites": [{**{k: i.get(k) for k in ("id", "email", "name", "phone", "roles", "function", "level", "created_at", "expires_at")},
                         "service": service_of(i), "service_label": SEAT_LABELS.get(service_of(i) or "", "Direction")} for i in invites],
            "roles": [{"key": k, "label": ROLE_LABELS[k]} for k in ROLES], "services": services,
            "totals": {"used": sum(used.values()), "limit": sum(limits.values()), "full": sum(1 for s in services if s["used"] >= s["limit"])},
            "direction": {k: {"used": used[k], "limit": limits[k]} for k in ("directeur", "administratrice")},
            "delegation": {**DEFAULT_DELEGATION, **(p["clinic"].get("admin_delegation") or {})},
            "delegation_labels": {k: v[0] for k, v in DELEGATIONS.items()}, "is_director": "directeur" in p["roles"],
            "can_manage": can(p["roles"], p["modules"], "team", "w", p["extra"])}


def _clean_roles(roles: list[str]) -> list[str]:
    out = [r for r in dict.fromkeys(roles) if r in ROLES]
    if not out:
        raise HTTPException(400, "Choisissez au moins un rôle.")
    return out


def _director_only_roles(p: dict, roles: list[str]) -> None:
    """L'administratrice (même déléguée) ne crée ni ne donne les rôles de direction."""
    if "directeur" not in p["roles"] and {"directeur", "administratrice"} & set(roles):
        raise HTTPException(403, "Seul le directeur gère les comptes de direction.")


@router.post("/team/invite")
async def team_invite(body: InviteIn, p: dict = Depends(clinic_access("team", "w"))):
    if body.service in SERVICES_TEAM:
        label, _, role, functions = SERVICES_TEAM[body.service]
        if body.function not in functions:
            raise HTTPException(400, f"Fonction attendue pour {label} : {', '.join(functions)}.")
        roles, extra = [role], {"service": body.service, "function": body.function, "level": body.level}
    elif body.service == "administratrice":
        roles, extra = ["administratrice"], {"service": None, "function": "Administratrice", "level": None}
    else:
        raise HTTPException(400, "Choisissez le service.")
    _director_only_roles(p, roles)
    if extra["level"] == "responsable":
        await assert_one_lead(p["clinic_id"], body.service)
    await assert_seat(p["clinic"], roles)
    inv = await _send_invite(p["clinic"], body.email, body.name, roles, p["user"], {**extra, "phone": body.phone.strip()})
    await audit(p["clinic_id"], p["user"], p["roles"], "Invitation envoyée", f"{inv['email']} ({extra['function']})")
    return inv


@router.post("/team/invites/{invite_id}/resend")
async def team_resend_invite(invite_id: str, p: dict = Depends(clinic_access("team", "w"))):
    """Nouveau lien (l'ancien ne marche plus), valable 7 jours à partir de maintenant."""
    inv = await p["repo"].find_one("clinic_invites", {"id": invite_id, "status": "PENDING"})
    if not inv:
        raise HTTPException(404, "Invitation introuvable.")
    _director_only_roles(p, inv["roles"])
    if inv["expires_at"] <= _now().isoformat():
        await assert_seat(p["clinic"], inv["roles"], invite_id=invite_id)
    token = secrets.token_urlsafe(32)
    inv = await p["repo"].update("clinic_invites", {"id": invite_id}, {"$set": {"token_hash": _hash(token), "created_at": _now().isoformat(),
                                                                               "expires_at": (_now() + timedelta(hours=INVITE_HOURS)).isoformat()}})
    status = await mail_invite(p["clinic"], inv, token)
    await audit(p["clinic_id"], p["user"], p["roles"], "Invitation renvoyée", inv["email"])
    return {"id": invite_id, "email_status": status, "expires_at": inv["expires_at"]}


@router.delete("/team/invites/{invite_id}")
async def team_cancel_invite(invite_id: str, p: dict = Depends(clinic_access("team", "w"))):
    cur = await p["repo"].find_one("clinic_invites", {"id": invite_id, "status": "PENDING"}, {"roles": 1})
    if cur:
        _director_only_roles(p, cur["roles"])
    inv = await p["repo"].update("clinic_invites", {"id": invite_id, "status": "PENDING"}, {"$set": {"status": "CANCELLED"}})
    if not inv:
        raise HTTPException(404, "Invitation introuvable.")
    await audit(p["clinic_id"], p["user"], p["roles"], "Invitation annulée", inv["email"])
    return {"status": "CANCELLED"}


class MemberIn(BaseModel):
    roles: list[str] | None = None
    active: bool | None = None
    specialty: str | None = Field(default=None, max_length=80)
    signature_png: str | None = Field(default=None, max_length=300000)
    can_validate_lab: bool | None = None
    level: str | None = Field(default=None, pattern="^(agent|responsable)$")
    function: str | None = Field(default=None, max_length=60)


@router.patch("/team/{member_id}")
async def team_update(member_id: str, body: MemberIn, p: dict = Depends(clinic_access("team", "w"))):
    r = p["repo"]
    m = await r.find_one("clinic_members", {"id": member_id})
    if not m:
        raise HTTPException(404, "Membre introuvable.")
    if "directeur" in m["roles"] and "directeur" not in p["roles"]:
        raise HTTPException(403, "L'administratrice ne peut ni modifier ni suspendre le directeur.")
    upd = {}
    if body.roles is not None:
        upd["roles"] = _clean_roles(body.roles)
        _director_only_roles(p, [x for x in upd["roles"] if x not in m["roles"]] + [x for x in m["roles"] if x not in upd["roles"]])
        await assert_seat(p["clinic"], [x for x in upd["roles"] if x not in m["roles"]] if m.get("status") == "ACTIVE" else upd["roles"], m["id"])
    if body.active and m.get("status") != "ACTIVE":
        await assert_seat(p["clinic"], upd.get("roles") or m["roles"], m["id"])
        if m.get("level") == "responsable" and body.level != "agent":
            await assert_one_lead(p["clinic_id"], service_of(m), m["id"])
    svc = service_of({**m, **({"roles": upd["roles"]} if "roles" in upd else {})})
    if body.level is not None and svc:
        if body.level == "responsable" and m.get("level") != "responsable":
            await assert_one_lead(p["clinic_id"], svc, m["id"])
        upd["level"] = body.level
        if svc == "laboratoire":
            upd["can_validate_lab"] = body.level == "responsable"
    if body.function is not None and svc:
        if body.function not in SERVICES_TEAM[svc][3]:
            raise HTTPException(400, f"Fonction attendue : {', '.join(SERVICES_TEAM[svc][3])}.")
        upd["function"] = body.function
    if "roles" in upd and svc != service_of(m):
        upd.update({"service": svc, "level": upd.get("level") or ("agent" if svc else None), "function": SERVICES_TEAM[svc][3][0] if svc else None})
    if body.active is not None:
        upd["status"] = "ACTIVE" if body.active else "DISABLED"
    if body.specialty is not None:
        upd["specialty"] = body.specialty.strip()
    if body.signature_png is not None:
        if body.signature_png and not body.signature_png.startswith("data:image/png;base64,"):
            raise HTTPException(400, "Signature : image PNG attendue.")
        upd["signature_png"] = body.signature_png or None
    if body.can_validate_lab is not None and "level" not in upd:
        upd["can_validate_lab"] = body.can_validate_lab
    if not upd:
        raise HTTPException(400, "Rien à modifier.")
    loses_director = "directeur" in m["roles"] and ("directeur" not in upd.get("roles", m["roles"]) or upd.get("status") == "DISABLED")
    if loses_director and await r.count("clinic_members", {"status": "ACTIVE", "roles": "directeur", "id": {"$ne": member_id}}) == 0:
        raise HTTPException(409, "La clinique doit garder au moins un directeur actif.")
    new = await r.update("clinic_members", {"id": member_id}, {"$set": upd})
    if ObjectId.is_valid(m["user_id"]) and upd.get("status") == "DISABLED":
        await db.users.update_one({"_id": ObjectId(m["user_id"]), "active_clinic_id": p["clinic_id"]}, {"$unset": {"active_clinic_id": ""}})
    what = []
    if "roles" in upd:
        what.append("rôles : " + ", ".join(ROLE_LABELS[x] for x in upd["roles"]))
    if "status" in upd:
        what.append("compte " + ("réactivé" if upd["status"] == "ACTIVE" else "désactivé"))
    what += [x for k, x in (("specialty", "spécialité"), ("signature_png", "signature"), ("can_validate_lab", "droit de validation labo"),
                            ("level", "niveau"), ("function", "fonction")) if k in upd]
    await audit(p["clinic_id"], p["user"], p["roles"], "Membre modifié", f"{m['name']} ({'; '.join(what)})")
    return _member_out(new)


@router.get("/options")
async def options(p: dict = Depends(clinic_access("options", "r"))):
    return {"clinic": _public_clinic(p["clinic"]), "modules": p["modules"],
            "catalog": [{"key": k, "label": label, "locked": locked} for k, label, _, locked in MODULES]}


class OptionsIn(BaseModel):
    modules: dict[str, bool] | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    address: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    phone: str | None = Field(default=None, max_length=30)
    timezone: str | None = Field(default=None, max_length=60)


@router.put("/options")
async def update_options(body: OptionsIn, p: dict = Depends(clinic_access("options", "w"))):
    upd, changes = {}, []
    labels = {k: label for k, label, _, _ in MODULES}
    for k, v in (body.modules or {}).items():
        if k not in labels:
            raise HTTPException(400, "Module inconnu.")
        if k in LOCKED_MODULES and v:
            raise HTTPException(400, f"{labels[k]} : pas encore disponible.")
        if p["modules"].get(k) != v:
            upd[f"modules.{k}"] = v
            changes.append(f"{labels[k]} {'activé' if v else 'désactivé'}")
    for k in ("name", "address", "city", "phone"):
        v = getattr(body, k)
        if v is not None and v.strip() != (p["clinic"].get(k) or ""):
            upd[k] = v.strip()
            changes.append(f"{k} modifié")
    if body.timezone and body.timezone != p["clinic"].get("timezone"):
        upd["timezone"] = _tz_ok(body.timezone)
        changes.append("fuseau horaire modifié")
    if upd:
        await db.clinic_tenants.update_one({"id": p["clinic_id"]}, {"$set": upd})
        await audit(p["clinic_id"], p["user"], p["roles"], "Options modifiées", "; ".join(changes))
    c = await db.clinic_tenants.find_one({"id": p["clinic_id"]}, {"_id": 0})
    return {"clinic": _public_clinic(c), "modules": modules_of(c)}


@router.get("/audit")
async def audit_log(page: int = Query(1, ge=1), p: dict = Depends(clinic_access("audit", "r"))):
    r = p["repo"]
    items = await r.find("clinic_audit", None, {"clinic_id": 0}).sort("at", -1).skip((page - 1) * 50).limit(50).to_list(50)
    for i in items:
        i["role_labels"] = [ROLE_LABELS.get(x, x) for x in i.get("roles") or []]
    return {"items": items, "total": await r.count("clinic_audit"), "page": page}


@router.get("/patients/{patient_id}/dossier")
async def open_record(patient_id: str, p: dict = Depends(clinic_access("medical_record", "r"))):
    """Dossier médical : rôle vérifié par la matrice, puis accord du patient vérifié par le mécanisme existant."""
    from routers.records import get_record
    out = await get_record(patient_id, p["user"])
    await audit(p["clinic_id"], p["user"], p["roles"], "Ouverture du dossier médical", f"Patient {patient_id[-6:]}")
    return out


async def clinic_header_for(doctor_user_id: str | None) -> dict | None:
    """En-tête des documents : nom et adresse de la clinique choisie par le médecin (mode Clinique seulement)."""
    if not doctor_user_id or not ObjectId.is_valid(doctor_user_id) or not await mode_enabled():
        return None
    u = await db.users.find_one({"_id": ObjectId(doctor_user_id)}, {"active_clinic_id": 1})
    members = await _memberships(doctor_user_id)
    m = next((x for x in members if x["clinic_id"] == (u or {}).get("active_clinic_id")), None)
    if not m or "medecin" not in m["roles"]:
        return None
    c = await db.clinic_tenants.find_one({"id": m["clinic_id"], "status": "ACTIVE"}, {"_id": 0})
    if not c:
        return None
    return {"name": c["name"], "address": ", ".join(x for x in (c.get("address"), c.get("city"), c.get("country")) if x),
            "phone": c.get("phone") or "", "email": "", "approval_number": ""}
