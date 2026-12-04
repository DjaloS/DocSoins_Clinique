"""Admin « Aide aux paiements » : paiements d'abonnement (Djomy), renvoi de lien, paiement hors ligne avec justificatif."""
import os
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from djomy import djomy_live, payment_link
from mailer import deliver
from routers.audit import log_admin_action
from subscription_lock import get_plans, activate

router = APIRouter(prefix="/api/admin/payment-help", tags=["payment-help"])
MAX_PROOF = 2_800_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/subscriptions")
async def list_payments(status: str | None = None, user: dict = Depends(require_roles("admin"))):
    q = {"status": status} if status in ("SUCCESSFUL", "PENDING", "FAILED") else {}
    rows = await db.subscription_payments.find(q, {"_id": 0, "proof": 0}).sort("created_at", -1).to_list(300)
    names = {}
    for r in rows:
        uid = r["user_id"]
        if uid not in names:
            u = await db.users.find_one({"_id": ObjectId(uid)}, {"name": 1, "phone": 1}) if ObjectId.is_valid(uid) else None
            names[uid] = (u or {}).get("name"), (u or {}).get("phone")
        r["doctor_name"], r["phone"] = names[uid]
    return {"items": rows}


class ResendIn(BaseModel):
    channel: str = Field(default="EMAIL", pattern="^(EMAIL|SMS|WHATSAPP)$")
    method: str = Field(default="ORANGE_MONEY", pattern="^(ORANGE_MONEY|MTN_MOMO|CARD)$")


@router.post("/subscriptions/{payment_id}/resend")
async def resend(payment_id: str, body: ResendIn, user: dict = Depends(require_roles("admin"))):
    old = await db.subscription_payments.find_one({"id": payment_id}, {"_id": 0})
    if not old:
        raise HTTPException(404, "Paiement introuvable")
    doctor = await db.users.find_one({"_id": ObjectId(old["user_id"])})
    if not doctor or not doctor.get("email"):
        raise HTTPException(400, "Aucune adresse e-mail pour ce médecin")
    ref = f"SUB-{uuid.uuid4().hex[:12].upper()}"
    back = f"{os.environ['FRONTEND_URL'].rstrip('/')}/forfaits?ref={ref}"
    pay = {"id": str(uuid.uuid4()), "reference": ref, "user_id": old["user_id"], "plan_name": old["plan_name"],
           "amount_gnf": (await get_plans())[old["plan_name"]]["price_gnf"], "status": "PENDING", "created_at": _now(), "resent_from": payment_id}
    if djomy_live():
        link = await payment_link(pay["amount_gnf"], ref, back, body.method)
        pay.update(provider="DJOMY", payment_url=link["payment_url"], link_reference=link["link_reference"])
    else:
        raise HTTPException(503, "Passerelle Djomy non configurée : activez le forfait à la main (onglet Formules)")
    await db.subscription_payments.insert_one(dict(pay))
    status = await deliver(doctor, "subscription", "Lien de paiement de votre forfait",
                           [f"Forfait {old['plan_name']} : {pay['amount_gnf']:,} GNF.".replace(",", " ")], link=pay["payment_url"], link_label="Payer mon forfait")
    await log_admin_action(str(user["_id"]), "SUBSCRIPTION_LINK_RESENT", old["user_id"], f"{ref} via {body.channel}")
    return {"reference": ref, "delivery": status, "simulated": pay["provider"] == "SIMULATED"}


class OfflineIn(BaseModel):
    user_id: str
    plan_name: str = Field(pattern="^(INDEPENDANT|CABINET|CLINIQUE)$")
    method: str = Field(pattern="^(CASH|TRANSFER)$")
    amount_gnf: int = Field(gt=0)
    reference: str = Field(default="", max_length=80)
    proof: str = Field(min_length=30, max_length=MAX_PROOF)
    proof_name: str = Field(default="justificatif", max_length=120)
    payment_id: str | None = None


@router.post("/subscriptions/offline")
async def offline(body: OfflineIn, user: dict = Depends(require_roles("admin"))):
    if not body.proof.startswith(("data:image/", "data:application/pdf")):
        raise HTTPException(400, "Justificatif : image ou PDF uniquement")
    u = await db.users.find_one({"_id": ObjectId(body.user_id), "role": "doctor"}) if ObjectId.is_valid(body.user_id) else None
    if not u:
        raise HTTPException(404, "Médecin introuvable")
    ref = f"SUB-OFF-{uuid.uuid4().hex[:8].upper()}"
    await db.subscription_payments.insert_one({
        "id": str(uuid.uuid4()), "reference": ref, "user_id": body.user_id, "plan_name": body.plan_name, "amount_gnf": body.amount_gnf,
        "status": "SUCCESSFUL", "provider": "OFFLINE", "offline_method": body.method, "external_reference": body.reference or None,
        "proof": body.proof, "proof_name": body.proof_name, "recorded_by": str(user["_id"]), "created_at": _now(), "paid_at": _now(),
        "replaces": body.payment_id})
    if body.payment_id:
        await db.subscription_payments.update_one({"id": body.payment_id, "status": {"$ne": "SUCCESSFUL"}},
                                                  {"$set": {"status": "FAILED", "resolved_by": ref}})
    sub = await activate(body.user_id, body.plan_name)
    await log_admin_action(str(user["_id"]), "SUBSCRIPTION_OFFLINE_PAYMENT", body.user_id, f"{ref} {body.method} {body.amount_gnf} GNF")
    return {"reference": ref, "expires_at": sub["expires_at"]}


@router.get("/subscriptions/{payment_id}/proof")
async def proof(payment_id: str, user: dict = Depends(require_roles("admin"))):
    p = await db.subscription_payments.find_one({"id": payment_id}, {"_id": 0, "proof": 1, "proof_name": 1})
    if not p or not p.get("proof"):
        raise HTTPException(404, "Aucun justificatif")
    return p
