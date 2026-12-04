"""Admin : abonnements et comptes (prolonger, activer, suspendre, bloquer, supprimer). Aucun contenu médical exposé."""
import os
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from mailer import deliver
from routers.audit import log_admin_action
from subscription_lock import ensure_subscription, get_plans
from trusted_device import assert_step_up

router = APIRouter(prefix="/api/admin/accounts", tags=["admin-accounts"])
admin_only = require_roles("admin")
PLAN_LABEL = {"ESSAI": "Essai", "INDEPENDANT": "Solo", "CABINET": "Cabinet", "CLINIQUE": "Clinique"}
STATE_LABEL = {"TRIAL": "Essai", "ACTIVE": "Actif", "EXPIRED": "Expiré", "SUSPENDED": "Suspendu", "BLOCKED": "Bloqué"}
UPCOMING = ("PENDING", "CONFIRMED", "ARRIVED")
PLAN_LINK = f"{os.environ['FRONTEND_URL'].rstrip('/')}/medecin?v=forfait"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fr(iso: str | None) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y") if iso else ""


def _state(u: dict, sub: dict | None) -> str:
    if u.get("account_status") == "BLOCKED":
        return "BLOCKED"
    if not sub:
        return "TRIAL"
    if sub.get("status") == "SUSPENDED":
        return "SUSPENDED"
    if sub.get("status") == "EXPIRED" or sub["expires_at"] <= _now().isoformat():
        return "EXPIRED"
    return "TRIAL" if sub.get("plan_name") == "ESSAI" else "ACTIVE"


async def _user(uid: str) -> dict:
    try:
        u = await db.users.find_one({"_id": ObjectId(uid)})
    except (InvalidId, TypeError):
        u = None
    if not u:
        raise HTTPException(404, "Compte introuvable")
    return u


async def _confirm(admin: dict, u: dict | None, typed: str, expected: str | None = None) -> None:
    """Nom du compte retapé, puis code de double authentification (une fois par action)."""
    want = (expected or (u or {}).get("name") or "").strip().lower()
    if not typed or typed.strip().lower() != want:
        raise HTTPException(400, "Tapez exactement le nom du compte pour confirmer.")
    assert_step_up(admin)
    await db.users.update_one({"_id": admin["_id"]}, {"$unset": {"step_up_until": ""}})


async def _has_medical(uid: str) -> bool:
    q = [{"doctor_user_id": uid}, {"patient_id": uid}]
    return bool(await db.consultations.find_one({"$or": q}, {"_id": 1}) or await db.medical_reports.find_one({"$or": q}, {"_id": 1})
                or await db.prescriptions.find_one({"$or": [{"doctor_id": uid}, {"patient_id": uid}]}, {"_id": 1}))


async def _log(admin: dict, kind: str, u: dict, action: str, reason: str, old=None, new=None) -> None:
    await log_admin_action(str(admin["_id"]), kind, str(u["_id"]), f"{action} · {u.get('name')} · motif : {reason or 'aucun'}"
                           + (f" · ancien : {old} · nouveau : {new}" if old is not None or new is not None else ""),
                           account=u.get("name"), action=action, reason=reason, old_value=old, new_value=new)


async def _hide(uid: str, flag: str, on: bool) -> None:
    """Fiche masquée tant qu'un blocage OU une suspension est en cours (deux drapeaux séparés)."""
    await db.doctors.update_one({"user_id": uid}, {"$set": {flag: True}} if on else {"$unset": {flag: ""}})
    d = await db.doctors.find_one({"user_id": uid}, {"hidden_block": 1, "hidden_sub": 1})
    if d:
        hidden = bool(d.get("hidden_block") or d.get("hidden_sub"))
        await db.doctors.update_one({"user_id": uid}, {"$set": {"admin_hidden": True}} if hidden else {"$unset": {"admin_hidden": "", "hidden_by": ""}})


def _sub_text(s: dict | None) -> str:
    return f"{PLAN_LABEL.get(s.get('plan_name'), s.get('plan_name'))} {s.get('status')} jusqu'au {_fr(s.get('expires_at'))}" if s else "aucun"


@router.get("/doctors")
async def list_doctors(state: str = "", plan: str = "", city: str = "", ending: bool = False, admin: dict = Depends(admin_only)):
    docs = await db.doctors.find({"user_id": {"$exists": True}}, {"_id": 0, "id": 1, "user_id": 1, "name": 1, "city": 1, "district": 1, "specialty": 1, "clinic_id": 1}).to_list(1000)
    uids = [ObjectId(d["user_id"]) for d in docs if ObjectId.is_valid(d.get("user_id") or "")]
    users = {str(u["_id"]): u for u in await db.users.find({"_id": {"$in": uids}}, {"account_status": 1, "email": 1, "created_at": 1}).to_list(1000)}
    subs = {s["user_id"]: s for s in await db.subscriptions.find({"user_id": {"$in": list(users)}}, {"_id": 0}).to_list(1000)}
    soon = (_now() + timedelta(days=7)).isoformat()
    out = []
    for d in docs:
        u, s = users.get(d["user_id"]), subs.get(d["user_id"])
        if not u:
            continue
        st = _state(u, s)
        item = {**d, "user_id": d["user_id"], "email": u.get("email"), "state": st, "state_label": STATE_LABEL[st], "plan": (s or {}).get("plan_name", "ESSAI"),
                "expires_at": (s or {}).get("expires_at"), "created_at": u.get("created_at")}
        if (state and st != state) or (plan and item["plan"] != plan) or (city and (d.get("city") or "").lower() != city.lower()):
            continue
        if ending and not (st == "TRIAL" and item["expires_at"] and item["expires_at"] <= soon):
            continue
        out.append(item)
    cities = sorted({d.get("city") for d in docs if d.get("city")})
    return {"items": sorted(out, key=lambda x: x["name"] or ""), "cities": cities}


@router.get("/patients")
async def list_patients(state: str = "", q: str = "", admin: dict = Depends(admin_only)):
    flt: dict = {"role": "patient"}
    if state == "BLOCKED":
        flt["account_status"] = "BLOCKED"
    elif state == "DELETION_PENDING":
        flt["account_status"] = "DELETION_PENDING"
    elif state == "ACTIVE":
        flt["account_status"] = {"$nin": ["BLOCKED", "DELETION_PENDING"]}
    if q.strip():
        flt["$or"] = [{"name": {"$regex": q.strip(), "$options": "i"}}, {"email": {"$regex": q.strip(), "$options": "i"}}, {"phone": {"$regex": q.strip().replace("+", r"\+")}}]
    us = await db.users.find(flt, {"name": 1, "email": 1, "phone": 1, "account_status": 1, "created_at": 1}).sort("created_at", -1).to_list(300)
    lab = {"BLOCKED": "Bloqué", "DELETION_PENDING": "En cours de suppression"}
    return {"items": [{"id": str(u["_id"]), "name": u.get("name"), "email": u.get("email"), "phone": u.get("phone"), "created_at": u.get("created_at"),
                       "state": u.get("account_status") if u.get("account_status") in lab else "ACTIVE", "state_label": lab.get(u.get("account_status"), "Actif")} for u in us]}


@router.get("/users/{uid}")
async def account_detail(uid: str, admin: dict = Depends(admin_only)):
    u = await _user(uid)
    role = u.get("role")
    sub = await db.subscriptions.find_one({"user_id": uid}, {"_id": 0}) if role == "doctor" else None
    pays = await db.subscription_payments.find({"user_id": uid}, {"_id": 0, "reference": 1, "plan_name": 1, "months": 1, "amount_gnf": 1, "status": 1, "method": 1, "created_at": 1}).sort("created_at", -1).to_list(50) if role == "doctor" else []
    doc = await db.doctors.find_one({"user_id": uid}, {"_id": 0, "id": 1}) if role == "doctor" else None
    upcoming = await db.appointments.count_documents({"doctor_id": doc["id"], "status": {"$in": list(UPCOMING)}, "date": {"$gte": _now().strftime("%Y-%m-%d")}}) if doc else 0
    medical = await _has_medical(uid)
    return {"id": uid, "name": u.get("name"), "email": u.get("email"), "phone": u.get("phone"), "role": role, "account_status": u.get("account_status", "ACTIVE"),
            "blocked_reason": u.get("blocked_reason"), "state": _state(u, sub) if role == "doctor" else None, "subscription": sub, "payments": pays,
            "upcoming_appointments": upcoming, "has_medical": medical, "protected": role == "admin"}


class SubIn(BaseModel):
    action: str = Field(pattern=r"^(extend|activate|change|suspend|reactivate|end)$")
    reason: str = Field("", max_length=300)
    confirm_name: str = ""
    days: int = Field(0, ge=0, le=1100)
    months: int = Field(0, ge=0, le=36)
    end_date: str | None = None
    plan: str | None = None
    mode: str = "now"


@router.post("/users/{uid}/subscription")
async def subscription_action(uid: str, body: SubIn, admin: dict = Depends(admin_only)):
    u = await _user(uid)
    if u.get("role") != "doctor":
        raise HTTPException(400, "Seuls les médecins ont un abonnement")
    if body.action in ("extend", "suspend", "end") and not body.reason.strip():
        raise HTTPException(400, "Le motif est obligatoire")
    plans = await get_plans()
    if body.action in ("activate", "change") and body.plan not in plans:
        raise HTTPException(400, "Choisissez un forfait : Solo, Cabinet ou Clinique")
    if body.action == "extend":
        if not (body.days or body.months or body.end_date):
            raise HTTPException(400, "Indiquez des jours, des mois ou une nouvelle date de fin")
        if body.end_date:
            try:
                datetime.strptime(body.end_date, "%Y-%m-%d")
            except ValueError:
                raise HTTPException(400, "Date de fin invalide")
        if body.end_date and f"{body.end_date}T23:59" <= _now().isoformat()[:16]:
            raise HTTPException(400, "La nouvelle date de fin doit être dans le futur")
    await _confirm(admin, u, body.confirm_name)
    sub = await ensure_subscription(uid)
    old, now = _sub_text(sub), _now()
    cur = datetime.fromisoformat(sub["expires_at"])
    upd: dict = {"updated_at": now.isoformat()}
    if body.action == "extend":
        if body.end_date:
            new = datetime.fromisoformat(f"{body.end_date}T23:59:00+00:00")
        else:
            new = max(cur, now) + timedelta(days=body.days + 30 * body.months)
        if new <= now:
            raise HTTPException(400, "La nouvelle date de fin doit être dans le futur")
        upd.update({"expires_at": new.isoformat(), "status": "TRIAL" if sub["plan_name"] == "ESSAI" else "ACTIVE"})
        mail = (f"Votre {'essai' if sub['plan_name'] == 'ESSAI' else 'abonnement'} DocSoins est prolongé", [f"Nouvelle date de fin : {_fr(new.isoformat())}."])
    elif body.action == "activate":
        months = max(1, body.months)
        new = max(cur, now) if sub["status"] == "ACTIVE" else now
        new = new + timedelta(days=30 * months)
        amount = plans[body.plan]["price_gnf"] * months
        ref = f"ADM-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        await db.subscription_payments.insert_one({"reference": ref, "user_id": uid, "plan_name": body.plan, "months": months, "amount_gnf": amount,
                                                   "status": "SUCCESSFUL", "method": "ADMIN_MANUAL", "created_at": now.isoformat(), "admin_id": str(admin["_id"])})
        await db.admin_receipts.insert_one({"id": ref, "user_id": uid, "plan_name": body.plan, "months": months, "amount_gnf": amount, "reason": body.reason,
                                            "created_at": now.isoformat(), "admin_id": str(admin["_id"])})
        upd.update({"plan_name": body.plan, "status": "ACTIVE", "price_gnf": plans[body.plan]["price_gnf"], "expires_at": new.isoformat()})
        mail = ("Votre forfait DocSoins est activé", [f"Forfait {PLAN_LABEL[body.plan]} pour {months} mois, jusqu'au {_fr(new.isoformat())}.", f"Reçu n° {ref} : paiement reçu en main propre."])
    elif body.action == "change":
        upd.update({"plan_name": body.plan, "price_gnf": plans[body.plan]["price_gnf"], **({"status": "ACTIVE"} if sub["status"] == "TRIAL" else {})})
        mail = ("Votre forfait DocSoins a changé", [f"Nouveau forfait : {PLAN_LABEL[body.plan]}, jusqu'au {_fr(sub['expires_at'])}."])
    elif body.action == "suspend":
        upd.update({"status": "SUSPENDED", "status_before_suspend": sub["status"]})
        await _hide(uid, "hidden_sub", True)
        mail = ("Votre abonnement DocSoins est suspendu", [f"Motif : {body.reason}.", "Vous gardez l'accès en lecture à vos dossiers et à votre caisse.",
                                                           "Les nouveaux rendez-vous sont impossibles et votre fiche n'apparaît plus dans l'annuaire."])
    elif body.action == "reactivate":
        upd["status"] = sub.get("status_before_suspend") or ("TRIAL" if sub["plan_name"] == "ESSAI" else "ACTIVE")
        await _hide(uid, "hidden_sub", False)
        mail = ("Votre abonnement DocSoins est réactivé", ["Les rendez-vous et votre fiche dans l'annuaire sont de nouveau actifs."])
    else:
        if body.mode == "now":
            upd.update({"status": "EXPIRED", "expires_at": now.isoformat()})
            mail = ("Votre abonnement DocSoins est terminé", [f"Fin immédiate. Motif : {body.reason}.", "Vos données sont conservées."])
        else:
            upd["end_at_term"] = True
            mail = ("Votre abonnement DocSoins prendra fin", [f"Il se termine le {_fr(sub['expires_at'])} et ne sera pas renouvelé. Motif : {body.reason}."])
    await db.subscriptions.update_one({"user_id": uid}, {"$set": upd})
    new_sub = await db.subscriptions.find_one({"user_id": uid}, {"_id": 0})
    await _log(admin, "SUBSCRIPTION_ADMIN", u, body.action, body.reason, old, _sub_text(new_sub))
    await deliver(u, "subscription", mail[0], [f"Bonjour {u.get('name')},", *mail[1]], link=PLAN_LINK, link_label="Voir mon forfait")
    return {"subscription": new_sub}


class TrialsIn(BaseModel):
    days: int = Field(ge=1, le=365)
    reason: str = Field("", max_length=300)
    confirm_name: str = ""


async def _trial_plan(days: int) -> list[dict]:
    now = _now().isoformat()
    out = []
    for s in await db.subscriptions.find({"plan_name": "ESSAI", "status": "TRIAL", "expires_at": {"$gt": now}}, {"_id": 0}).to_list(1000):
        u = await db.users.find_one({"_id": ObjectId(s["user_id"])}, {"name": 1, "created_at": 1}) if ObjectId.is_valid(s["user_id"]) else None
        if not u:
            continue
        start = u.get("created_at") or s.get("created_at")
        new = (datetime.fromisoformat(start) + timedelta(days=days)).isoformat()
        out.append({"user_id": s["user_id"], "name": u.get("name"), "signed_up": start, "current_end": s["expires_at"], "new_end": max(new, s["expires_at"])})
    return out


@router.post("/trials/preview")
async def trials_preview(body: TrialsIn, admin: dict = Depends(admin_only)):
    return {"items": await _trial_plan(body.days)}


@router.post("/trials/extend")
async def trials_extend(body: TrialsIn, admin: dict = Depends(admin_only)):
    if not body.reason.strip():
        raise HTTPException(400, "Le motif est obligatoire")
    await _confirm(admin, None, body.confirm_name, "PROLONGER")
    items = await _trial_plan(body.days)
    for it in items:
        if it["new_end"] == it["current_end"]:
            continue
        await db.subscriptions.update_one({"user_id": it["user_id"]}, {"$set": {"expires_at": it["new_end"], "updated_at": _now().isoformat()}})
        u = await _user(it["user_id"])
        await _log(admin, "SUBSCRIPTION_ADMIN", u, "extend_trials", body.reason, _fr(it["current_end"]), _fr(it["new_end"]))
        await deliver(u, "subscription", "Votre essai DocSoins est prolongé", [f"Bonjour {u.get('name')},", f"Nouvelle date de fin de l'essai : {_fr(it['new_end'])}."],
                      link=PLAN_LINK, link_label="Voir mon forfait")
    return {"updated": sum(1 for it in items if it["new_end"] != it["current_end"]), "items": items}


class BlockIn(BaseModel):
    reason: str = Field("", max_length=300)
    confirm_name: str = ""
    appointments: str = Field("keep", pattern=r"^(keep|cancel)$")


@router.post("/users/{uid}/block")
async def block(uid: str, body: BlockIn, admin: dict = Depends(admin_only)):
    u = await _user(uid)
    if u.get("role") == "admin":
        raise HTTPException(403, "Le compte admin ne peut pas être bloqué")
    if not body.reason.strip():
        raise HTTPException(400, "Le motif est obligatoire")
    await _confirm(admin, u, body.confirm_name)
    now = _now().isoformat()
    old = u.get("account_status", "ACTIVE")
    await db.users.update_one({"_id": u["_id"]}, {"$set": {"account_status": "BLOCKED", "status_before_block": old, "blocked_reason": body.reason, "blocked_at": now},
                                                  "$inc": {"token_version": 1}})
    cancelled = 0
    if u.get("role") == "doctor":
        await _hide(uid, "hidden_block", True)
        for s in await db.users.find({"role": "secretary", "team_owner_id": uid, "account_status": {"$nin": ["BLOCKED", "REVOKED"]}}).to_list(50):
            await db.users.update_one({"_id": s["_id"]}, {"$set": {"account_status": "BLOCKED", "status_before_block": s.get("account_status", "ACTIVE"), "blocked_via": uid,
                                                                  "blocked_reason": "Cabinet bloqué", "blocked_at": now}, "$inc": {"token_version": 1}})
        if body.appointments == "cancel":
            from routers.appointments import do_cancel
            from patient_notify import cancelled_by_cabinet
            doc = await db.doctors.find_one({"user_id": uid}, {"id": 1})
            for a in await db.appointments.find({"doctor_id": doc["id"], "status": {"$in": list(UPCOMING)}, "date": {"$gte": now[:10]}}, {"_id": 0}).to_list(500) if doc else []:
                await do_cancel(a, "admin", "Médecin indisponible")
                await cancelled_by_cabinet(a, "Médecin absent")
                cancelled += 1
    await _log(admin, "ACCOUNT_BLOCK", u, "block", body.reason, old, "BLOCKED" + (f" · {cancelled} rendez-vous annulés" if cancelled else ""))
    await deliver(u, "security", "Votre compte DocSoins est bloqué", [f"Bonjour {u.get('name')},", f"Votre compte est bloqué. Motif : {body.reason}.",
                                                                    "Pour toute question, écrivez à contact@docsoins.com."], in_app=False)
    return {"status": "BLOCKED", "cancelled": cancelled}


class ReasonIn(BaseModel):
    reason: str = Field("", max_length=300)
    confirm_name: str = ""


@router.post("/users/{uid}/unblock")
async def unblock(uid: str, body: ReasonIn, admin: dict = Depends(admin_only)):
    u = await _user(uid)
    if u.get("account_status") != "BLOCKED":
        raise HTTPException(400, "Ce compte n'est pas bloqué")
    await _confirm(admin, u, body.confirm_name)
    back = u.get("status_before_block") or "ACTIVE"
    await db.users.update_one({"_id": u["_id"]}, {"$set": {"account_status": back}, "$unset": {"status_before_block": "", "blocked_reason": "", "blocked_at": ""}})
    if u.get("role") == "doctor":
        await _hide(uid, "hidden_block", False)
        for s in await db.users.find({"blocked_via": uid, "account_status": "BLOCKED"}).to_list(50):
            await db.users.update_one({"_id": s["_id"]}, {"$set": {"account_status": s.get("status_before_block") or "ACTIVE"},
                                                          "$unset": {"blocked_via": "", "status_before_block": "", "blocked_reason": "", "blocked_at": ""}})
    await _log(admin, "ACCOUNT_UNBLOCK", u, "unblock", body.reason, "BLOCKED", back)
    await deliver(u, "security", "Votre compte DocSoins est débloqué", [f"Bonjour {u.get('name')},", "Vous pouvez de nouveau vous connecter."])
    return {"status": back}


@router.post("/users/{uid}/delete")
async def delete_account(uid: str, body: ReasonIn, admin: dict = Depends(admin_only)):
    u = await _user(uid)
    if u.get("role") == "admin":
        raise HTTPException(403, "Le compte admin ne peut pas être supprimé")
    medical = await _has_medical(uid)
    if medical and u.get("role") != "patient":
        raise HTTPException(409, "Ce compte a des dossiers médicaux : bloquez-le plutôt")
    await _confirm(admin, u, body.confirm_name)
    if medical:  # patient avec documents : règle existante (désactivation 30 jours puis suppression)
        from account_delete import _deactivate
        res = await _deactivate(u)
        await _log(admin, "ACCOUNT_DELETE", u, "delete_scheduled", body.reason, u.get("account_status", "ACTIVE"), "DELETION_PENDING")
        return {"status": "DELETION_PENDING", **res}
    if u.get("role") == "doctor":
        await db.doctors.delete_one({"user_id": uid})
        await db.subscriptions.delete_one({"user_id": uid})
    await db.users.delete_one({"_id": u["_id"]})
    await _log(admin, "ACCOUNT_DELETE", u, "delete", body.reason, u.get("account_status", "ACTIVE"), "DELETED")
    return {"status": "DELETED"}
