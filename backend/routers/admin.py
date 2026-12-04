"""Administration : feature flags, approbation téléconsultation, cabinets, statistiques."""
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from settings_store import get_settings, get_notif_settings, PAYMENT_KEYS
from djomy import SUBMERCHANT_READY
from notifications import notify_doctor_decision
from routers.doctors import has_schedule, phone_ok
from routers.schedules import regenerate, DEFAULT as DEFAULT_SCHEDULE
from routers.audit import log_admin_action
import whatsapp as wa

router = APIRouter(prefix="/api/admin", tags=["admin"])
v1_router = APIRouter(prefix="/api/v1/admin", tags=["admin-v1"])


@router.get("/settings")
async def read_settings(user: dict = Depends(require_roles("admin"))):
    return await get_settings()


class SettingsIn(BaseModel):
    video_teleconsultation_enabled: bool | None = None
    online_payment_enabled: bool | None = None
    phone_signup_enabled: bool | None = None
    clinic_trial_days: int | None = Field(None, ge=7, le=365)
    subscription_payments_enabled: bool | None = None
    trial_days: int | None = Field(None, ge=1, le=365)
    payment_methods_active: dict[str, bool] | None = None
    subscription_methods: dict[str, bool] | None = None
    app_store_url: str | None = Field(None, max_length=300)
    play_store_url: str | None = Field(None, max_length=300)


@router.patch("/settings")
async def update_settings(body: SettingsIn, user: dict = Depends(require_roles("admin"))):
    await get_settings()
    if body.online_payment_enabled and not SUBMERCHANT_READY:
        raise HTTPException(409, "Activable uniquement quand l'intégration Djomy sous-marchands (versement direct au médecin) existera.")
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if body.payment_methods_active is not None:
        updates["payment_methods_active"] = {m: bool(body.payment_methods_active.get(m, m == "CASH")) for m in PAYMENT_KEYS}
    if body.subscription_methods is not None:
        updates["subscription_methods"] = {m: bool(body.subscription_methods.get(m)) for m in ("ORANGE_MONEY", "MTN_MOMO")}
    for k in ("app_store_url", "play_store_url"):
        v = updates.get(k)
        if v and not v.startswith("https://"):
            raise HTTPException(400, "Le lien doit commencer par https://")
    if updates:
        await db.app_settings.update_one({"_id": "global"}, {"$set": updates})
    return await get_settings()


@router.get("/doctors")
async def list_all_doctors(user: dict = Depends(require_roles("admin"))):
    items = await db.doctors.find({}, {"_id": 0, "signature_png": 0}).to_list(200)
    return {"items": items}


PROVIDER_KEYS = {"sms": "SMS_PROVIDER_API_KEY", "whatsapp": "WHATSAPP_API_KEY"}


async def _notif_state() -> dict:
    n = await get_notif_settings()
    day = datetime.now(timezone.utc).date().isoformat()
    sent = await db.email_log.count_documents({"at": {"$regex": f"^{day}"}, "status": {"$nin": ["failed", "skipped"]}})
    for k, c in n["channels"].items():
        c["configured"] = k == "email" or (wa.configured(c.get("provider") or "") if k == "whatsapp" else bool(os.environ.get(PROVIDER_KEYS[k])))
        c["secret_name"] = "BREVO_API_KEY" if k == "email" else (", ".join(wa.SECRETS.get(c.get("provider") or "", ["WHATSAPP_API_KEY"])) if k == "whatsapp" else PROVIDER_KEYS[k])
        c["sent_today"] = sent if k == "email" else 0
    docs = await db.doctors.find({"is_demo": {"$ne": True}}, {"_id": 0, "id": 1, "name": 1, "notif_disabled": 1}).to_list(500)
    return {**n, "doctors": docs, "whatsapp_templates": wa.TEMPLATES}


@router.get("/notifications")
async def notif_settings(user: dict = Depends(require_roles("admin"))):
    return await _notif_state()


class ChannelIn(BaseModel):
    enabled: bool
    provider: str = Field("", max_length=40)
    daily_quota: int = Field(100, ge=0, le=100000)
    phone_number_id: str = Field("", max_length=40)
    business_account_id: str = Field("", max_length=40)
    from_number: str = Field("", max_length=20)


class NotifIn(BaseModel):
    channels: dict[str, ChannelIn]
    usages: dict[str, bool]


@router.put("/notifications")
async def save_notif(body: NotifIn, user: dict = Depends(require_roles("admin"))):
    for k, c in body.channels.items():
        if k not in PROVIDER_KEYS and k != "email":
            raise HTTPException(400, "Canal inconnu")
        if k == "whatsapp" and c.enabled:
            raise HTTPException(409, "WhatsApp reste désactivé tant que les modèles Meta ne sont pas approuvés")
        if k == "whatsapp" and c.provider not in ("", "meta", "twilio"):
            raise HTTPException(400, "Fournisseur WhatsApp : Meta Cloud API ou Twilio")
        if k == "whatsapp":  # champs de l'autre fournisseur vidés
            if c.provider != "meta":
                c.phone_number_id = c.business_account_id = ""
            if c.provider != "twilio":
                c.from_number = ""
        if k == "sms" and c.enabled and not os.environ.get(PROVIDER_KEYS[k]):
            raise HTTPException(409, f"Ajoutez d'abord la clé {PROVIDER_KEYS[k]} dans les secrets pour activer ce canal")
    data = {"channels": {k: c.model_dump() for k, c in body.channels.items()},
            "usages": {k: v for k, v in body.usages.items() if k in ("confirmation", "reminder", "cancellation", "documents")}}
    await db.app_settings.update_one({"_id": "global"}, {"$set": {"notifications": data}}, upsert=True)
    return await _notif_state()


class DoctorNotifIn(BaseModel):
    enabled: bool


@router.patch("/notifications/doctors/{doctor_id}")
async def doctor_notif(doctor_id: str, body: DoctorNotifIn, user: dict = Depends(require_roles("admin"))):
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"notif_disabled": not body.enabled}})
    return {"ok": True}


class TestIn(BaseModel):
    channel: str
    to: str | None = Field(None, max_length=20)


@router.post("/notifications/test")
async def notif_test(body: TestIn, user: dict = Depends(require_roles("admin"))):
    if body.channel == "whatsapp":
        if not body.to:
            raise HTTPException(400, "Indiquez le numéro WhatsApp qui recevra le test")
        return await wa.send_test((await get_notif_settings())["channels"]["whatsapp"], body.to)
    if body.channel != "email":
        raise HTTPException(409, f"Canal {body.channel.upper()} non configuré : aucun fournisseur ni clé {PROVIDER_KEYS.get(body.channel, '')}")
    from mailer import deliver
    status = await deliver(user, "test", "Test d'envoi DocSoins", ["Ceci est un e-mail de test envoyé depuis l'administration DocSoins."], in_app=False)
    return {"status": status, "to": user.get("email")}


class ApproveIn(BaseModel):
    is_telemed_approved: bool


@router.patch("/doctors/{doctor_id}/approve-telemed")
async def approve_telemed(doctor_id: str, body: ApproveIn, user: dict = Depends(require_roles("admin"))):
    res = await db.doctors.update_one({"id": doctor_id}, {"$set": {"is_telemed_approved": body.is_telemed_approved}})
    if res.matched_count == 0:
        raise HTTPException(404, "Médecin introuvable")
    return {"id": doctor_id, "is_telemed_approved": body.is_telemed_approved}


# --------------------------- Cabinets / structures ---------------------------
class ClinicIn(BaseModel):
    name: str = Field(min_length=2)
    quartier: str = ""
    commune: str = ""
    ville: str = "Conakry"
    phone: str = ""
    email: str = ""
    approval_number: str = ""


async def _check_clinic(clinic_id: str | None):
    if clinic_id and not await db.clinics.find_one({"id": clinic_id}):
        raise HTTPException(404, "Cabinet introuvable")


@router.get("/clinics")
async def list_clinics(user: dict = Depends(require_roles("admin"))):
    clinics = await db.clinics.find({}, {"_id": 0}).sort("name", 1).to_list(500)
    return {"items": clinics}


@router.post("/clinics")
async def create_clinic(body: ClinicIn, user: dict = Depends(require_roles("admin"))):
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "created_at": datetime.now(timezone.utc).isoformat()}
    await db.clinics.insert_one(dict(doc))
    return doc


@router.patch("/clinics/{clinic_id}")
async def update_clinic(clinic_id: str, body: ClinicIn, user: dict = Depends(require_roles("admin"))):
    res = await db.clinics.update_one({"id": clinic_id}, {"$set": body.model_dump()})
    if res.matched_count == 0:
        raise HTTPException(404, "Cabinet introuvable")
    return await db.clinics.find_one({"id": clinic_id}, {"_id": 0})


class DoctorAdminIn(BaseModel):
    clinic_id: str | None = None
    onmg_number: str | None = None


@router.patch("/doctors/{doctor_id}")
async def update_doctor(doctor_id: str, body: DoctorAdminIn, user: dict = Depends(require_roles("admin"))):
    updates = body.model_dump(exclude_unset=True)
    await _check_clinic(updates.get("clinic_id"))
    res = await db.doctors.update_one({"id": doctor_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(404, "Médecin introuvable")
    return await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "signature_png": 0})


@router.get("/secretaries")
async def list_secretaries(user: dict = Depends(require_roles("admin"))):
    docs = await db.users.find({"role": "secretary"}, {"name": 1, "email": 1, "clinic_id": 1}).to_list(500)
    return {"items": [{"id": str(d["_id"]), "name": d.get("name"), "email": d.get("email"),
                       "clinic_id": d.get("clinic_id")} for d in docs]}


class SecretaryAdminIn(BaseModel):
    clinic_id: str | None = None


@router.patch("/secretaries/{user_id}")
async def update_secretary(user_id: str, body: SecretaryAdminIn, user: dict = Depends(require_roles("admin"))):
    await _check_clinic(body.clinic_id)
    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Secrétaire introuvable")
    res = await db.users.update_one({"_id": oid, "role": "secretary"}, {"$set": {"clinic_id": body.clinic_id}})
    if res.matched_count == 0:
        raise HTTPException(404, "Secrétaire introuvable")
    return {"id": user_id, "clinic_id": body.clinic_id}


NO_DISTRICT = "Quartier non renseigné"


def _visible(d: dict) -> bool:
    return bool(d.get("is_verified_by_admin") and (d.get("consultation_fee_gnf") or 0) > 0 and has_schedule(d) and d.get("status") != "SUSPENDED"
                and d.get("specialty") and d.get("district") and d.get("address") and (phone_ok(d) or d.get("phone_grandfathered"))
                and not (d.get("is_demo") and os.environ.get("SHOW_DEMO_DOCTORS") != "true"))


@router.get("/stats")
async def stats(user: dict = Depends(require_roles("admin"))):
    now = datetime.now(timezone.utc)
    month = now.strftime("%Y-%m")
    patients = await db.users.count_documents({"role": "patient"})
    all_docs = await db.doctors.find({}, {"_id": 0, "signature_png": 0, "bio": 0}).to_list(2000)
    pending = [d for d in all_docs if not d.get("is_verified_by_admin") and d.get("status") != "REJECTED"]
    no_onmg = [d for d in all_docs if d.get("user_id") and not (d.get("onmg_number") or "").strip() and d.get("status") != "REJECTED"]
    appts_month = await db.appointments.count_documents({"date": {"$regex": f"^{month}"}, "status": {"$ne": "CANCELLED"}})
    subs = await db.subscriptions.find({"status": "ACTIVE", "expires_at": {"$gt": now.isoformat()}}, {"_id": 0, "user_id": 1, "expires_at": 1, "plan_name": 1}).to_list(5000)
    soon = (now + timedelta(days=7)).isoformat()
    names = {d.get("user_id"): d.get("name") for d in all_docs}
    expiring = [{"user_id": s["user_id"], "name": names.get(s["user_id"]), "expires_at": s["expires_at"]} for s in subs if s["expires_at"] <= soon and s["user_id"] in names]
    paid = await db.subscription_payments.find({"status": "SUCCESSFUL", "paid_at": {"$regex": f"^{month}"}}, {"_id": 0, "amount_gnf": 1}).to_list(5000)
    sec_requests = await db.secretariat_requests.find({"status": "PENDING"}, {"_id": 0}).to_list(100)
    todo = {"applications": [{"id": d["id"], "name": d.get("name")} for d in pending],
            "secretariat_requests": [{"owner_id": r["owner_id"], "name": r.get("doctor_name"), "created_at": r["created_at"]} for r in sec_requests],
            "expiring": expiring, "no_onmg": [{"id": d["id"], "name": d.get("name")} for d in no_onmg]}
    doctors = len(all_docs)
    appts = await db.appointments.count_documents({})
    success_invoices = await db.invoices.find({"status": "SUCCESSFUL"}, {"_id": 0, "amount_gnf": 1, "method": 1, "doctor_id": 1}).to_list(5000)
    revenue = sum(i["amount_gnf"] for i in success_invoices)
    by_method = {"CASH": 0, "ORANGE_MONEY": 0, "MTN_MOMO": 0}
    for i in success_invoices:
        by_method[i["method"]] = by_method.get(i["method"], 0) + i["amount_gnf"]
    doctors_map = {d["id"]: d.get("district") or NO_DISTRICT for d in all_docs}
    by_district: dict = {}
    for i in success_invoices:
        dist = doctors_map.get(i["doctor_id"]) or NO_DISTRICT
        by_district[dist] = by_district.get(dist, 0) + i["amount_gnf"]
    return {"patients": patients, "doctors": doctors, "appointments": appts, "visible_doctors": sum(_visible(d) for d in all_docs),
            "pending_applications": len(pending), "appointments_month": appts_month, "active_subscriptions": len(subs),
            "docsoins_revenue_month_gnf": sum(p.get("amount_gnf") or 0 for p in paid), "todo": todo,
            "revenue_gnf": revenue, "revenue_by_method": by_method,
            "revenue_by_district": [{"quartier": k, "montant": v} for k, v in sorted(by_district.items(), key=lambda x: -x[1])]}


@router.get("/doctors-without-onmg")
async def doctors_without_onmg(user: dict = Depends(require_roles("admin"))):
    docs = await db.doctors.find({"user_id": {"$ne": None}, "status": {"$ne": "REJECTED"}, "$or": [{"onmg_number": {"$exists": False}}, {"onmg_number": {"$in": [None, ""]}}, {"onmg_number": {"$regex": r"^\s*$"}}]},
                                 {"_id": 0, "id": 1, "user_id": 1, "name": 1, "specialty": 1, "district": 1, "onmg_reminded_at": 1, "created_at": 1}).sort("name", 1).to_list(500)
    for d in docs:
        u = await db.users.find_one({"_id": ObjectId(d["user_id"])}, {"email": 1}) if ObjectId.is_valid(d["user_id"]) else None
        d["email"] = (u or {}).get("email")
    return {"items": docs}


@router.post("/doctors/{doctor_id}/onmg-reminder")
async def onmg_reminder(doctor_id: str, user: dict = Depends(require_roles("admin"))):
    from mailer import deliver
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "user_id": 1, "name": 1})
    u = await db.users.find_one({"_id": ObjectId(d["user_id"])}) if d and ObjectId.is_valid(d.get("user_id") or "") else None
    if not u:
        raise HTTPException(404, "Médecin introuvable")
    base = os.environ["FRONTEND_URL"].rstrip("/")
    status = await deliver(u, "info", "Ajoutez votre n° d'Ordre pour signer vos documents",
                           [f"Bonjour {d.get('name', '')},", "Votre n° d'inscription à l'Ordre (ONMG) n'est pas encore renseigné sur DocSoins.",
                            "Sans ce numéro, vous ne pouvez pas signer d'ordonnance ni de compte rendu."],
                           link=f"{base}/medecin?v=cabinet&s=profil", link_label="Compléter Mon profil")
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"onmg_reminded_at": datetime.now(timezone.utc).isoformat()}})
    await log_admin_action(str(user["_id"]), "ONMG_REMINDER", doctor_id, f"Relance n° d'Ordre envoyée à {d.get('name')}")
    return {"email_status": status}


# --------------------------- Inscriptions professionnelles ---------------------------
@router.get("/doctor-applications")
async def doctor_applications(user: dict = Depends(require_roles("admin"))):
    docs = await db.doctors.find({"is_verified_by_admin": False, "status": {"$ne": "REJECTED"}}, {"_id": 0, "signature_png": 0}).sort("created_at", -1).to_list(200)
    for d in docs:
        u = await db.users.find_one({"_id": ObjectId(d["user_id"])}, {"email": 1, "phone": 1}) if d.get("user_id") else None
        c = await db.clinics.find_one({"id": d.get("clinic_id")}, {"_id": 0}) if d.get("clinic_id") else None
        d["email"], d["phone"] = (u or {}).get("email"), (u or {}).get("phone")
        d["clinic"] = c
    return {"items": docs}


def _kyb_status(d: dict) -> str:
    if d.get("status") == "SUSPENDED":
        return "SUSPENDED"
    return "VALIDATED" if d.get("is_verified_by_admin") else "PENDING"


@router.get("/kyb")
async def kyb_console(user: dict = Depends(require_roles("admin"))):
    docs = await db.doctors.find({"status": {"$ne": "REJECTED"}}, {"_id": 0, "signature_png": 0, "bio": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        d["kyb_status"] = _kyb_status(d)
        d["missing"] = [label for label, ok in (("tarif", (d.get("consultation_fee_gnf") or 0) > 0), ("horaires", has_schedule(d))) if not ok]
        d["visibility"] = "PENDING" if not d.get("is_verified_by_admin") else ("INCOMPLETE" if d["missing"] or d.get("status") == "SUSPENDED" or (d.get("is_demo") and os.environ.get("SHOW_DEMO_DOCTORS") != "true") else "VISIBLE")
        if d.get("is_demo") and os.environ.get("SHOW_DEMO_DOCTORS") != "true":
            d["missing"].append("compte de démonstration masqué")
    return {"items": docs}


class SuspendIn(BaseModel):
    suspended: bool


@router.post("/doctors/{doctor_id}/suspend")
async def suspend_doctor(doctor_id: str, body: SuspendIn, user: dict = Depends(require_roles("admin"))):
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "user_id": 1, "is_verified_by_admin": 1, "name": 1})
    if not d:
        raise HTTPException(404, "Praticien introuvable")
    status = "SUSPENDED" if body.suspended else ("ACTIVE" if d.get("is_verified_by_admin") else "PENDING")
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"status": status}})
    if d.get("user_id") and ObjectId.is_valid(d["user_id"]):
        uid = ObjectId(d["user_id"])
        if body.suspended:
            await db.users.update_one({"_id": uid, "account_status": {"$ne": "REVOKED"}}, {"$set": {"account_status": "SUSPENDED"}, "$inc": {"token_version": 1}})
        else:
            await db.users.update_one({"_id": uid, "account_status": "SUSPENDED"}, {"$set": {"account_status": "ACTIVE"}})
    scope = "compte et profil" if d.get("user_id") else "profil seul (pas de compte de connexion)"
    await log_admin_action(str(user["_id"]), "APPROVE_DOCTOR", doctor_id, f"{'Suspension' if body.suspended else 'Réactivation'} du praticien {d.get('name')} ({scope})")
    return {"id": doctor_id, "kyb_status": "SUSPENDED" if body.suspended else _kyb_status({**d, "status": status})}



class VerifyIn(BaseModel):
    approve: bool
    reason: str = ""


@router.post("/doctors/{doctor_id}/verify")
async def verify_doctor(doctor_id: str, body: VerifyIn, user: dict = Depends(require_roles("admin"))):
    return await _decide(doctor_id, body.approve, body.reason, user)


@v1_router.post("/doctors/{doctor_id}/approve")
async def approve_doctor(doctor_id: str, user: dict = Depends(require_roles("admin"))):
    """Active le profil : is_verified_by_admin = True → visible immédiatement dans l'annuaire public."""
    return await _decide(doctor_id, True, "", user)


async def _decide(doctor_id: str, approve: bool, reason: str, user: dict) -> dict:
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "user_id": 1, "name": 1})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    if not approve and not reason.strip():
        raise HTTPException(400, "Indiquez le motif du refus")
    status = "ACTIVE" if approve else "REJECTED"
    now = datetime.now(timezone.utc).isoformat()
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"status": status, "is_verified_by_admin": approve,
                                                           "verified_at": now, "verified_by": str(user["_id"]),
                                                           "rejection_reason": reason if not approve else None}})
    u = None
    if d.get("user_id"):
        await db.users.update_one({"_id": ObjectId(d["user_id"])}, {"$set": {"account_status": status}})
        u = await db.users.find_one({"_id": ObjectId(d["user_id"])}, {"email": 1})
    if approve:
        await regenerate(doctor_id, DEFAULT_SCHEDULE)
        await db.doctors.update_one({"id": doctor_id, "schedule": {"$exists": False}}, {"$set": {"schedule": DEFAULT_SCHEDULE}})
        await log_admin_action(str(user["_id"]), "APPROVE_DOCTOR", doctor_id, f"Validation du compte médecin {d['name']}" + (f" ({u['email']})" if u else ""))
    if approve and u:  # e-mail de bienvenue (Brevo, expéditeur docsoins.com)
        from mailer import deliver
        nom = re.sub(r"^\s*dr\.?\s+", "", d["name"], flags=re.I).strip()
        full = await db.users.find_one({"_id": ObjectId(d["user_id"])})
        status_mail = await deliver(full, "welcome", f"Bienvenue sur DocSoins, Dr {nom}", [
            f"Bonjour Dr {nom},", "Votre compte est validé. Bienvenue sur DocSoins.",
            f"Votre essai gratuit dure {(await get_settings()).get('trial_days', 60)} jours. Choisissez un forfait quand vous voulez, depuis « Mon forfait ».",
            "Votre fiche n'apparaît dans l'annuaire que lorsqu'elle est complète. Vérifiez ces éléments :",
            *[f"□ {x}" for x in ("Photo", "Spécialité", "Quartier et adresse", "Téléphone du cabinet", "Tarif", "Horaires",
                                 "N° d'Ordre", "Signature", "Présentation courte")],
            "Cela prend quelques minutes."],
            link=f"{os.environ['FRONTEND_URL'].rstrip('/')}/medecin?v=cabinet", link_label="Compléter ma fiche")
        return {"id": doctor_id, "status": status, "is_verified_by_admin": approve, "email_sent": status_mail == "sent"}
    emailed = await notify_doctor_decision(u["email"], d["name"], approve, reason) if u else False
    return {"id": doctor_id, "status": status, "is_verified_by_admin": approve, "email_sent": emailed}
