"""Endpoints déclenchés par les tâches planifiées de la plateforme (crons)."""
import os
import hmac
import logging
from datetime import datetime, timezone, timedelta

from bson import ObjectId

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks

from database import db
from notify import notify_user
from routers.appointments import send_due_reminders
from routers.schedules import extend_all

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/cron", tags=["cron"])


def _check_auth(request: Request):
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    token = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(token, f"Bearer {secret}"):
        raise HTTPException(status_code=401, detail="Unauthorized")


async def _run_reminders():
    try:
        n = await send_due_reminders()
        logger.info("Rappels de RDV traités: %s", n)
    except Exception as e:
        logger.error("Erreur lors de l'envoi des rappels: %s", e)
    try:
        logger.info("Créneaux prolongés: %s", await extend_all())
    except Exception as e:
        logger.error("Erreur prolongation des créneaux: %s", e)
    try:
        logger.info("Rappels d'expiration de forfait: %s", await send_expiry_reminders())
    except Exception as e:
        logger.error("Erreur rappels d'expiration: %s", e)
    try:
        logger.info("Rappels de contrôle conseillé: %s", await send_control_reminders())
    except Exception as e:
        logger.error("Erreur rappels de contrôle: %s", e)
    try:
        from secretariat import sync_all
        logger.info("Secrétariats suspendus: %s", await sync_all())
    except Exception as e:
        logger.error("Erreur suspension secrétariats: %s", e)
    try:
        from routers.payout import send_payout_reminders
        logger.info("Rappels moyens d'encaissement: %s", await send_payout_reminders())
    except Exception as e:
        logger.error("Erreur rappels encaissement: %s", e)


async def send_control_reminders() -> int:
    """Contrôle conseillé sans rendez-vous : rappel au patient 3 jours avant la date conseillée (aucune information médicale)."""
    from mailer import deliver, user_by_id
    from patient_notify import title_name, dmy
    now = datetime.now(timezone.utc)
    target = (now + timedelta(days=3)).date()
    base = os.environ.get("FRONTEND_URL", "").rstrip("/")
    sent = 0
    async for c in db.consultations.find({"status": "DONE", "control.days": {"$gt": 0}, "control.appointment_id": None, "control_reminded": {"$ne": True}},
                                         {"_id": 0, "id": 1, "patient_id": 1, "doctor_user_id": 1, "doctor_name": 1, "control": 1, "finished_at": 1}):
        due = (datetime.fromisoformat(c["finished_at"]) + timedelta(days=int(c["control"]["days"]))).date()
        if due > target:
            continue
        if due >= now.date():
            doc = await db.doctors.find_one({"user_id": c.get("doctor_user_id")}, {"_id": 0, "id": 1})
            await deliver(await user_by_id(c["patient_id"]), "appointment", "Pensez à votre rendez-vous de contrôle",
                          [f"{title_name(c.get('doctor_name'))} vous a conseillé un contrôle vers le {dmy(due.isoformat())}.",
                           "Prenez rendez-vous dès maintenant pour garder un créneau."],
                          link=f"{base}/medecin/{(doc or {}).get('id', '')}", link_label="Prendre rendez-vous")
            sent += 1
        await db.consultations.update_one({"id": c["id"]}, {"$set": {"control_reminded": True}})
    return sent


async def send_expiry_reminders() -> int:
    """Rappel au médecin 7, 3 et 1 jour avant la fin de son forfait (une fois par palier et par échéance)."""
    now = datetime.now(timezone.utc)
    window = {"$gt": now.isoformat(), "$lte": (now + timedelta(days=7)).isoformat()}
    subs = await db.subscriptions.find({"status": {"$in": ["ACTIVE", "TRIAL"]}, "expires_at": window}, {"_id": 0}).to_list(500)
    sent = 0
    for s in subs:
        left = (datetime.fromisoformat(s["expires_at"]) - now).days + 1
        tier = next((t for t in (1, 3, 7) if left <= t), None)
        key = f"{s['expires_at']}:{tier}"
        if not tier or s.get("reminder_sent_for") == key or not ObjectId.is_valid(s["user_id"]):
            continue
        doctor = await db.users.find_one({"_id": ObjectId(s["user_id"])})
        if not doctor:
            continue
        end = datetime.fromisoformat(s["expires_at"]).strftime("%d/%m/%Y")
        base = os.environ["FRONTEND_URL"].rstrip("/")
        await notify_user({**doctor, "notify_channel": doctor.get("notify_channel") or "SMS"},
                          f"DocSoins : votre forfait se termine le {end}. Choisissez votre formule pour garder l'accès à votre cabinet : {base}/medecin?v=cabinet&s=forfait",
                          subject="Votre forfait expire bientôt", tpl="SUB_EXPIRY", variables=[doctor.get("name", ""), end])
        await db.subscriptions.update_one({"user_id": s["user_id"]}, {"$set": {"reminder_sent_for": key}})
        sent += 1
    return sent


@router.post("/appointment-reminders")
async def appointment_reminders(request: Request, background_tasks: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    _check_auth(request)
    run_id = request.headers.get("X-Webhook-Id") or f"manual-{datetime.now(timezone.utc).isoformat()}"
    try:
        await db.cron_runs.insert_one({"run_id": run_id, "job": "appointment-reminders",
                                       "at": datetime.now(timezone.utc).isoformat()})
    except Exception:
        return {"status": "duplicate"}
    background_tasks.add_task(_run_reminders)
    from account_delete import purge_due
    background_tasks.add_task(purge_due)
    return {"status": "accepted"}



@router.post("/unread-messages")
async def unread_messages(request: Request, background_tasks: BackgroundTasks):
    _check_auth(request)
    from routers.messages import email_unread
    background_tasks.add_task(email_unread)
    return {"status": "accepted"}
