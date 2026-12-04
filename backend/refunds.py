"""Remboursements Djomy des rendez-vous payés en ligne. PRÉPARÉ MAIS DÉSACTIVÉ : le paiement en ligne des patients reste « Bientôt »."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from database import db
from settings_store import get_settings

DEADLINES = (2, 24, 48)
STATUS_LABEL = {"PAID": "Payé", "REFUND_PENDING": "Remboursement en cours", "REFUNDED": "Remboursé"}


async def enabled() -> bool:
    return bool((await get_settings()).get("patient_online_payment_enabled"))


def policy(doctor: dict) -> dict:
    """Règles affichées au patient AVANT le paiement."""
    h = doctor.get("refund_deadline_hours") if doctor.get("refund_deadline_hours") in DEADLINES else 24
    return {"deadline_hours": h, "text": [f"Annulation par vous jusqu'à {h} h avant : remboursement complet.",
                                          f"Moins de {h} h avant : pas de remboursement, vous pouvez déplacer le rendez-vous une fois.",
                                          "Annulation par le médecin : remboursement complet automatique."]}


def refund_due(appt: dict, doctor: dict, by: str) -> bool:
    if by != "patient":
        return True
    starts = datetime.strptime(f"{appt['date']} {appt['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    return starts - datetime.now(timezone.utc) >= timedelta(hours=policy(doctor)["deadline_hours"])


async def request_refund(appt: dict) -> None:
    """À brancher sur l'API de remboursement Djomy (endpoint + webhook de confirmation) une fois validée avec Djomy."""
    if not await enabled():
        raise HTTPException(503, "Paiement en ligne des patients non activé")
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"payment_status": "REFUND_PENDING",
                                                                 "refund_requested_at": datetime.now(timezone.utc).isoformat()}})
    raise HTTPException(501, "Remboursement Djomy en attente de l'API de remboursement")
