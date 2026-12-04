"""Forfaits SaaS : statut, souscription / renouvellement via Djomy (SIMULÉ sans identifiants)."""
import math
import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_roles
from database import db
from djomy import djomy_live, direct_payment, payment_details, guinea_local
from settings_store import get_settings
from subscription_lock import get_plans, activate, ensure_subscription, is_active, owner_ids

router = APIRouter(prefix="/api/v1/subscriptions", tags=["subscriptions"])
OFFLINE_PAYMENT = "Paiement par Orange Money ou en espèces auprès de DocSoins : contactez-nous (contact@docsoins.com)."


class RenewIn(BaseModel):
    plan_name: str = Field(pattern="^(INDEPENDANT|CABINET|CLINIQUE)$")
    months: int = Field(1)
    method: str = Field(pattern="^(ORANGE_MONEY|MTN_MOMO)$")
    phone: str = Field(min_length=8, max_length=20)
    clinic_name: str | None = Field(default=None, max_length=120)
    clinic_address: str | None = Field(default=None, max_length=200)
    clinic_city: str | None = Field(default=None, max_length=80)


SUCCESS = ("SUCCESS", "SUCCESSFUL", "COMPLETED")
FAILED = {"FAILED": "FAILED", "CANCELLED": "CANCELLED", "TIMEOUT": "TIMEOUT", "EXPIRED": "TIMEOUT"}


async def sub_methods() -> list[str]:
    s = (await get_settings()).get("subscription_methods") or {"ORANGE_MONEY": True, "MTN_MOMO": True}
    return [m for m in ("ORANGE_MONEY", "MTN_MOMO") if s.get(m)]


def _public(sub: dict, active: bool) -> dict:
    left = (datetime.fromisoformat(sub["expires_at"]) - datetime.now(timezone.utc)).total_seconds()
    return {"plan_name": sub["plan_name"], "status": sub["status"], "price_gnf": sub.get("price_gnf", 0),
            "expires_at": sub["expires_at"], "active": active, "days_left": max(0, math.ceil(left / 86400))}


@router.get("/plans")
async def plans():
    on = await payments_on()
    live = on and djomy_live()
    return {"items": [{"id": k, **v} for k, v in (await get_plans()).items()], "online_payment": live, "payments_enabled": on,
            "methods": await sub_methods() if live else [], "test_mode": live and "sandbox" in os.environ.get("DJOMY_API_URL", "")}


async def payments_on() -> bool:
    """Réglage admin « Paiements en ligne » (éteint par défaut) : pilote tout paiement en ligne."""
    from settings_store import get_settings
    return bool((await get_settings()).get("subscription_payments_enabled"))


@router.get("/me")
async def my_subscription(user: dict = Depends(require_roles("doctor", "secretary"))):
    owners = await owner_ids(user)
    if not owners:
        return {"subscription": None, "can_pay": False}
    subs = [await ensure_subscription(uid) for uid in owners]
    states = [(s, await is_active(s)) for s in subs]
    sub, active = next((st for st in states if st[1]), states[0])
    from routers.clinic_mode import trial_available, trial_days
    return {"subscription": _public(sub, active), "can_pay": user["role"] == "doctor", "phone": user.get("phone") or "",
            "clinic_trial": {"available": await trial_available(user), "days": await trial_days()}}


@router.post("/renew")
async def renew(body: RenewIn, user: dict = Depends(require_roles("doctor"))):
    plan = (await get_plans())[body.plan_name]
    if body.months not in (1, 3, 6, 12):
        raise HTTPException(400, "Durée possible : 1, 3, 6 ou 12 mois")
    if not await payments_on():
        raise HTTPException(403, "Le paiement en ligne n'est pas encore disponible. Votre essai continue. L'équipe DocSoins peut activer votre formule.")
    if not djomy_live():
        raise HTTPException(503, OFFLINE_PAYMENT)
    if body.method not in await sub_methods():
        raise HTTPException(400, "Ce moyen de paiement est désactivé")
    phone = guinea_local(body.phone)
    amount = plan["price_gnf"] * body.months  # montant calculé côté serveur uniquement
    ref = f"SUB-{uuid.uuid4().hex[:12].upper()}"
    payment = {"id": str(uuid.uuid4()), "reference": ref, "user_id": str(user["_id"]), "plan_name": body.plan_name, "months": body.months,
               "amount_gnf": amount, "method": body.method, "phone": phone, "status": "PENDING", "provider": "DJOMY",
               "clinic": {"name": body.clinic_name, "address": body.clinic_address, "city": body.clinic_city} if plan.get("clinic_access") else None,
               "created_at": datetime.now(timezone.utc).isoformat()}
    await db.subscription_payments.insert_one(dict(payment))
    try:
        tx = await direct_payment(amount, body.method, phone, ref)
    except HTTPException as e:
        await db.subscription_payments.update_one({"reference": ref}, {"$set": {"status": "FAILED", "failure_reason": str(e.detail)}})
        raise HTTPException(502, "Djomy n'a pas pu envoyer la demande de paiement. Réessayez.")
    await db.subscription_payments.update_one({"reference": ref}, {"$set": {"pay_id": tx["pay_id"]}})
    return {"reference": ref, "amount_gnf": amount, "status": "PENDING"}


@router.get("/status/{reference}")
async def pay_status(reference: str, user: dict = Depends(require_roles("doctor"))):
    """Interroge Djomy (source de vérité) puis active le forfait une seule fois."""
    pay = await db.subscription_payments.find_one({"reference": reference, "user_id": str(user["_id"])}, {"_id": 0})
    if not pay:
        raise HTTPException(404, "Paiement introuvable")
    if pay["status"] == "PENDING" and pay.get("pay_id"):
        await handle_djomy_subscription(reference)
        pay = await db.subscription_payments.find_one({"reference": reference}, {"_id": 0})
    sub = await ensure_subscription(pay["user_id"])
    return {"status": pay["status"], "reason": pay.get("failure_reason"), "subscription": _public(sub, await is_active(sub))}


@router.post("/confirm/{reference}")
async def confirm(reference: str, user: dict = Depends(require_roles("doctor"))):
    pay = await db.subscription_payments.find_one({"reference": reference, "user_id": str(user["_id"])})
    if not pay:
        raise HTTPException(404, "Paiement introuvable")
    if pay["status"] != "SUCCESSFUL":
        raise HTTPException(409, "Paiement en attente de confirmation Djomy")
    sub = await ensure_subscription(pay["user_id"])
    return {"subscription": _public(sub, True)}


async def handle_djomy_subscription(reference: str) -> bool:
    """Webhook ou suivi : statut relu chez Djomy, montant / devise / référence vérifiés, activation idempotente."""
    pay = await db.subscription_payments.find_one({"reference": reference})
    if not pay:
        return False
    if pay["status"] != "PENDING" or not pay.get("pay_id"):
        return True
    d = await payment_details(pay["pay_id"])
    status = str(d.get("status", "PENDING")).upper()
    if status in SUCCESS:
        paid = d.get("paidAmount", d.get("amount"))
        ref_ok = d.get("merchantPaymentReference") == reference
        if paid is None or int(float(paid)) != pay["amount_gnf"] or str(d.get("currency") or "GNF").upper() != "GNF" or not ref_ok:
            await db.subscription_payments.update_one({"_id": pay["_id"], "status": "PENDING"},
                                                      {"$set": {"status": "FAILED", "failure_reason": "Montant ou référence non conforme"}})
            return True
        res = await db.subscription_payments.update_one({"_id": pay["_id"], "status": "PENDING"},
                                                        {"$set": {"status": "SUCCESSFUL", "paid_at": datetime.now(timezone.utc).isoformat()}})
        if res.modified_count:
            await activate(pay["user_id"], pay["plan_name"], pay.get("months", 1), pay.get("clinic"))
    elif status in FAILED:
        label = {"FAILED": "Paiement refusé ou solde insuffisant", "CANCELLED": "Paiement annulé sur le téléphone", "TIMEOUT": "Pas de validation sur le téléphone dans le délai"}[FAILED[status]]
        await db.subscription_payments.update_one({"_id": pay["_id"], "status": "PENDING"},
                                                  {"$set": {"status": FAILED[status], "failure_reason": d.get("failureReason") or label}})
    return True
