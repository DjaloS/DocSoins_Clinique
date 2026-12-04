"""Reçus patients émis par le médecin / cabinet (aucune information médicale) et signalement « Je n'ai pas effectué ce paiement »."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from database import db
from auth import require_roles
from mailer import deliver, user_by_id

router = APIRouter(prefix="/api/receipts", tags=["receipts"])
LABELS = {"CASH": "Espèces", "ORANGE_MONEY": "Orange Money", "MTN_MOMO": "MTN MoMo", "CARD": "Carte"}


async def create_receipt(invoice: dict) -> dict | None:
    if not invoice.get("patient_id"):
        return None
    d = await db.doctors.find_one({"id": invoice["doctor_id"]}, {"_id": 0, "name": 1, "clinic_id": 1, "clinic_name": 1, "district": 1, "address": 1}) or {}
    clinic = await db.clinics.find_one({"id": d.get("clinic_id")}, {"_id": 0, "name": 1, "address": 1, "district": 1}) if d.get("clinic_id") else None
    addr = ", ".join(filter(None, [(clinic or {}).get("name") or d.get("clinic_name"), (clinic or {}).get("address") or d.get("address"),
                                   (clinic or {}).get("district") or d.get("district")]))
    now = datetime.now(timezone.utc)
    rec = {"id": str(uuid.uuid4()), "number": f"R-{now:%Y%m%d}-{uuid.uuid4().hex[:6].upper()}", "patient_id": invoice["patient_id"],
           "doctor_id": invoice["doctor_id"], "doctor_name": d.get("name"), "clinic_address": addr or None, "date": now.isoformat(),
           "amount_gnf": invoice["amount_gnf"], "method": invoice.get("method", "CASH"), "invoice_id": invoice["id"],
           "amount_received_gnf": invoice.get("amount_received_gnf"), "change_gnf": invoice.get("change_gnf"),
           "due_gnf": invoice.get("due_gnf") if invoice.get("partial") else None}
    await db.receipts.insert_one(dict(rec))
    await deliver(await user_by_id(invoice["patient_id"]), "receipt", "Votre reçu de paiement",
                  [f"Reçu {rec['number']} : {rec['amount_gnf']:,} GNF réglés à {rec['doctor_name']} ({LABELS.get(rec['method'], rec['method'])}).".replace(",", " "),
                   "Votre reçu (PDF) est disponible dans votre espace DocSoins."])
    return rec


@router.get("/mine")
async def mine(user: dict = Depends(require_roles("patient"))):
    return {"items": await db.receipts.find({"patient_id": str(user["_id"])}, {"_id": 0}).sort("date", -1).to_list(100)}


@router.post("/{receipt_id}/dispute")
async def dispute(receipt_id: str, user: dict = Depends(require_roles("patient"))):
    r = await db.receipts.find_one({"id": receipt_id, "patient_id": str(user["_id"])}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Reçu introuvable")
    await db.payment_alerts.update_one({"receipt_id": receipt_id}, {"$setOnInsert": {
        "id": str(uuid.uuid4()), "receipt_id": receipt_id, "number": r["number"], "doctor_name": r["doctor_name"], "amount_gnf": r["amount_gnf"],
        "patient_name": user.get("name"), "status": "OPEN", "created_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    await db.receipts.update_one({"id": receipt_id}, {"$set": {"disputed": True}})
    return {"ok": True}


@router.get("/admin/alerts")
async def alerts(user: dict = Depends(require_roles("admin"))):
    return {"items": await db.payment_alerts.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)}
