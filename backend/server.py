"""DocSoins : API principale (FastAPI + MongoDB)."""
from dotenv import load_dotenv
load_dotenv()

import os
import logging

from fastapi import FastAPI, APIRouter, HTTPException, Request
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from database import db
from auth import auth_router, v1_auth_router
from settings_store import get_settings
from routers import messages, doctors, appointments, records, prescriptions, billing, admin, cron, patients, clinics, pro, schedules, waitlist, team, dlr, audit, subscriptions, reviews, drugs, care, devices, ai, walkin, consultations, icd10, reports, followup, payout, payment_help, notifications_center, receipts, secretariat, claim, deliveries, search, documents, demo_prep
from demo import demo_enabled
from storage import init_storage
from seed import seed_all

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="DocSoins e-Santé Guinée API")

api_router = APIRouter(prefix="/api")


@api_router.get("/")
async def root() -> dict:
    return {"message": "DocSoins API", "status": "ok"}


@api_router.get("/config/demo")
async def demo_config(request: Request) -> dict:
    if not demo_enabled(request):
        raise HTTPException(status_code=404, detail="Not Found")
    pwd = os.environ["SEED_USER_PASSWORD"]
    from database import db
    from demo import ATLA_PASSWORD, ATLA_QUICK, ATLA_TAG
    found = {u["email"] for u in await db.users.find({"demo_tag": ATLA_TAG, "account_status": "ACTIVE"}, {"email": 1}).to_list(50)}
    atla = [{"label": label, "email": email, "password": ATLA_PASSWORD} for label, email in ATLA_QUICK if email in found]
    return {"enabled": True, "accounts": [{"label": "Médecin", "email": "dr.diallo@keneya.gn", "password": pwd},
                                         {"label": "Secrétariat", "email": "secretariat@keneya.gn", "password": pwd},
                                         {"label": "Patient", "email": "patient@keneya.gn", "password": pwd}, *atla]}


@api_router.post("/client-errors")
async def client_error(body: dict) -> dict:
    logger.error("Erreur d'affichage client : %s | %s | %s", str(body.get("path"))[:200], str(body.get("message"))[:500], str(body.get("stack"))[:1500])
    return {"ok": True}


@api_router.get("/config")
async def public_config() -> dict:
    s = await get_settings()
    from settings_store import get_notif_settings
    n = await get_notif_settings()
    return {
        "video_teleconsultation_enabled": s.get("video_teleconsultation_enabled", False),
        "online_payment_enabled": s.get("online_payment_enabled", False),
        "payment_methods_active": s.get("payment_methods_active", {"CASH": True}),
        "app_store_url": s.get("app_store_url", ""), "play_store_url": s.get("play_store_url", ""),
        "reminder_channels": [k for k, c in n["channels"].items() if c["enabled"] and (k == "email" or os.environ.get("SMS_PROVIDER_API_KEY" if k == "sms" else "WHATSAPP_API_KEY"))],
        "phone_signup_enabled": s.get("phone_signup_enabled", True),
        "trial_days": s.get("trial_days", 60),
        "currency": "GNF",
        "country": "Guinée",
    }


app.include_router(api_router)
from account_delete import router as account_router  # noqa: E402
app.include_router(account_router)
from routers.phone_auth import router as phone_auth_router  # noqa: E402
app.include_router(phone_auth_router)
app.include_router(auth_router)
app.include_router(v1_auth_router)
app.include_router(doctors.seo_router)
app.include_router(doctors.router)
app.include_router(appointments.router)
app.include_router(appointments.slots_router)
app.include_router(records.router)
app.include_router(claim.router)
app.include_router(prescriptions.router)
app.include_router(prescriptions.v1_router)
app.include_router(drugs.router)
app.include_router(care.router)
app.include_router(walkin.router)
app.include_router(consultations.router)
app.include_router(icd10.router)
app.include_router(reports.router)
app.include_router(followup.router)
app.include_router(payout.router)
app.include_router(payment_help.router)
app.include_router(notifications_center.router)
app.include_router(receipts.router)
app.include_router(devices.router)
app.include_router(ai.router)
app.include_router(ai.admin_router)
app.include_router(billing.router)
app.include_router(admin.router)
app.include_router(demo_prep.router)
app.include_router(admin.v1_router)
app.include_router(cron.router)
app.include_router(patients.router)
app.include_router(clinics.router)
app.include_router(pro.router)
app.include_router(pro.v1_router)
app.include_router(waitlist.router)
from routers import live as live_router
app.include_router(live_router.router)
from routers import consult_drafts  # noqa: E402
app.include_router(consult_drafts.router)
from routers import admin_accounts  # noqa: E402
app.include_router(admin_accounts.router)
app.include_router(schedules.router)
app.include_router(team.router)
app.include_router(dlr.router)
app.include_router(audit.router)
app.include_router(subscriptions.router)
app.include_router(secretariat.router)
app.include_router(secretariat.admin_router)
app.include_router(reviews.router)
app.include_router(reviews.admin_router)
app.include_router(messages.router)
app.include_router(deliveries.router)
app.include_router(documents.router)
app.include_router(search.router)
from routers import rebook as _rebook
app.include_router(_rebook.router)
from routers import clinic_mode, clinic_visits, clinic_consult, clinic_services, clinic_loop, clinic_team, clinic_direction  # noqa: E402
app.include_router(clinic_direction.router)
app.include_router(clinic_team.router)
app.include_router(clinic_team.admin_router)
app.include_router(clinic_mode.router)
app.include_router(clinic_services.router)
app.include_router(clinic_loop.router)
app.include_router(clinic_consult.router)
app.include_router(clinic_visits.router)
app.include_router(clinic_mode.admin_router)
app.include_router(clinic_mode.invite_router)

frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000")
allow_origins = list({frontend_url, "http://localhost:3000"})
app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _strip_dr_dot() -> None:
    """« Dr. X » devient « Dr X » dans les noms enregistrés."""
    import re
    rx = re.compile(r"^Dr\.\s*")
    for coll in await db.list_collection_names():
        for field in ("name", "doctor_name", "full_name"):
            async for d in db[coll].find({field: {"$regex": r"^Dr\."}}, {field: 1}):
                if isinstance(d.get(field), str):
                    await db[coll].update_one({"_id": d["_id"]}, {"$set": {field: rx.sub("Dr ", d[field])}})


@app.on_event("startup")
async def startup() -> None:
    await db.users.create_index("email", unique=True)
    await db.users.create_index("login_phone", unique=True, sparse=True)
    await db.phone_signups.create_index("at", expireAfterSeconds=7200)
    only_ref = {"partialFilterExpression": {"client_ref": {"$type": "string"}}}
    await db.appointments.create_index([("patient_id", 1), ("client_ref", 1)], unique=True, **only_ref)
    await db.invoices.create_index([("doctor_id", 1), ("client_ref", 1)], unique=True, **only_ref)
    await db.password_reset_tokens.create_index("expires_at")
    await db.password_reset_tokens.create_index("token_hash", unique=True)
    await db.drug_catalog.create_index("key", unique=True)
    await clinic_mode.ensure_indexes()
    await clinic_visits.ensure_visit_indexes()
    await clinic_consult.ensure_consult_indexes()
    await db.rx_share_links.create_index("token_hash", unique=True)
    await db.login_attempts.create_index("email")
    await db.login_attempts.create_index("identifier")
    await db.reviews.create_index("appointment_id", unique=True)
    await db.reviews.create_index("doctor_id")
    await db.doctors.update_many({"rating": {"$exists": True}}, {"$unset": {"rating": ""}, "$set": {"rating_avg": None, "review_count": 0}})
    await db.password_reset_requests.create_index("email")
    await db.doctors.create_index("id", unique=True)
    await db.slots.create_index([("doctor_id", 1), ("date", 1)])
    await db.appointments.create_index("patient_id")
    await db.invoices.create_index("reference")
    await db.webhook_events.create_index("event_id", unique=True)
    await db.cron_runs.create_index("run_id", unique=True)
    await db.admin_users.create_index("email", unique=True)
    await db.prescriptions.create_index([("doctor_id", 1), ("client_ref", 1)], unique=True,
                                        partialFilterExpression={"client_ref": {"$type": "string"}})
    await db.admin_users.create_index("user_id", unique=True)
    await db.team_invites.create_index("token_hash", unique=True)
    await db.secretariat_options.create_index("owner_id", unique=True)
    await get_settings()
    await seed_all()
    await _strip_dr_dot()
    from clinic_catalogs import ensure_lab_refs
    from demo import ATLA_CLINIC_ID
    diffs = await ensure_lab_refs(ATLA_CLINIC_ID)
    if diffs:
        logging.getLogger("server").warning("Références labo existantes différentes, non remplacées : %s", ", ".join(diffs))
    fixed = await records.fix_none_allergies()
    from routers.appointments import close_past
    closed = await close_past()
    if closed:
        logger.info(f"Rendez-vous passés non pointés clôturés : {closed}.")
    if fixed:
        logger.info(f"Allergies : {fixed} dossier(s) corrigé(s) (« aucune » n'est plus une allergie).")
    migrated = await records.migrate_records()
    if migrated:
        logger.info(f"DMP : {migrated} dossier(s) migré(s) vers le chiffrement par champ.")
    try:
        init_storage()
    except Exception as e:
        logger.error(f"Stockage objet non initialisé : {e}")
    logger.info("DocSoins : démarrage et seed terminés.")


@app.on_event("shutdown")
async def shutdown() -> None:
    from database import client
    client.close()
