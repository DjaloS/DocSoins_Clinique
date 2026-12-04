"""Cliniques de démonstration (aperçu seulement, DEMO_MODE) : un compte par rôle. Supprimées hors aperçu à chaque démarrage."""
import logging
import os
from datetime import datetime, timezone

from auth import hash_password
from database import db
from demo import demo_enabled

logger = logging.getLogger(__name__)

CLINIC_A, CLINIC_B = "DEMO-CLINIQUE-A", "DEMO-CLINIQUE-B"
ADMIN_DEMO = ("admin.demo@keneya.gn", "Admin Démonstration")
ACCOUNTS = [  # e-mail, nom, rôles, clinique
    ("directeur.clinique@keneya.gn", "Dr Ibrahima Sow", ["directeur", "medecin"], CLINIC_A),
    ("administratrice.clinique@keneya.gn", "Fanta Camara", ["administratrice"], CLINIC_A),
    ("secretaire.clinique@keneya.gn", "Aminata Touré", ["secretaire"], CLINIC_A),
    ("medecin.clinique@keneya.gn", "Dr Mamadou Baldé", ["medecin"], CLINIC_A),
    ("infirmier.clinique@keneya.gn", "Ousmane Kaba", ["infirmier"], CLINIC_A),
    ("laboratoire.clinique@keneya.gn", "Mariam Condé", ["laboratoire"], CLINIC_A),
    ("pharmacie.clinique@keneya.gn", "Kadiatou Barry", ["pharmacie"], CLINIC_A),
    ("directeur.clinique2@keneya.gn", "Dr Awa Ndiaye", ["directeur"], CLINIC_B),
    ("secretaire.clinique2@keneya.gn", "Binta Diop", ["secretaire"], CLINIC_B),
]
DEMO_CLINIC_EMAILS = tuple(a[0] for a in ACCOUNTS) + (ADMIN_DEMO[0],)
CLINICS = [
    {"id": CLINIC_A, "name": "Clinique de démonstration Kaloum", "address": "Avenue de la République", "city": "Conakry",
     "country": "Guinée", "timezone": "Africa/Conakry", "phone": "+224 620 00 10 00"},
    {"id": CLINIC_B, "name": "Clinique de démonstration Dakar", "address": "Plateau", "city": "Dakar",
     "country": "Sénégal", "timezone": "Africa/Dakar", "phone": "+221 33 000 00 00"},
]


async def seed_demo_clinics() -> None:
    if not demo_enabled(None):
        await purge_demo_clinics()
        return
    now = datetime.now(timezone.utc).isoformat()
    pwd = hash_password(os.environ["SEED_USER_PASSWORD"])
    for c in CLINICS:
        await db.clinic_tenants.update_one({"id": c["id"]}, {"$setOnInsert": {**c, "status": "ACTIVE", "modules": {}, "options": {},
                                                                               "is_demo": True, "created_at": now}}, upsert=True)
        from clinic_catalogs import ensure_catalogs
        await ensure_catalogs(c["id"])
    for email, name, roles, cid in ACCOUNTS:
        await db.users.update_one({"email": email}, {"$setOnInsert": {"email": email, "name": name, "role": "clinic", "password_hash": pwd,
                                                                      "account_status": "ACTIVE", "token_version": 0, "is_demo": True,
                                                                      "active_clinic_id": cid, "created_at": now}}, upsert=True)
        uid = str((await db.users.find_one({"email": email}, {"_id": 1}))["_id"])
        await db.clinic_members.update_one({"clinic_id": cid, "user_id": uid},
                                           {"$setOnInsert": {"id": f"{cid}-{email.split('@')[0]}", "clinic_id": cid, "user_id": uid, "name": name,
                                                             "email": email, "roles": roles, "status": "ACTIVE", "is_demo": True, "created_at": now}}, upsert=True)
        if "laboratoire" in roles:
            await db.clinic_members.update_one({"clinic_id": cid, "user_id": uid, "can_validate_lab": {"$exists": False}}, {"$set": {"can_validate_lab": True}})
        if "medecin" in roles:
            await db.clinic_members.update_one({"clinic_id": cid, "user_id": uid, "specialty": {"$exists": False}}, {"$set": {"specialty": "Médecin généraliste"}})
    # Médecin de démonstration existant (agenda réel) : membre de la clinique A pour que ses rendez-vous du jour deviennent des visites.
    doc = await db.users.find_one({"email": "dr.diallo@keneya.gn"}, {"_id": 1, "name": 1})
    if doc:
        await db.clinic_members.update_one({"clinic_id": CLINIC_A, "user_id": str(doc["_id"])},
                                           {"$setOnInsert": {"id": f"{CLINIC_A}-dr-diallo", "clinic_id": CLINIC_A, "user_id": str(doc["_id"]), "name": doc.get("name"),
                                                             "email": "dr.diallo@keneya.gn", "roles": ["medecin"], "status": "ACTIVE", "is_demo": True, "created_at": now}}, upsert=True)
    # Compte admin de test (aperçu seulement) : connexion sans double authentification, comme les autres comptes de démonstration.
    email, name = ADMIN_DEMO
    await db.users.update_one({"email": email}, {"$setOnInsert": {"email": email, "name": name, "role": "admin", "admin_role": "ADMIN_STAFF",
                                                                  "password_hash": pwd, "account_status": "ACTIVE", "token_version": 0,
                                                                  "is_demo": True, "created_at": now}}, upsert=True)
    uid = str((await db.users.find_one({"email": email}, {"_id": 1}))["_id"])
    await db.admin_users.update_one({"user_id": uid}, {"$set": {"user_id": uid, "email": email, "first_name": "Admin", "last_name": "Démonstration",
                                                                "role": "ADMIN_STAFF", "is_active": True, "is_demo": True}}, upsert=True)


async def purge_demo_clinics() -> None:
    """Hors aperçu : aucune clinique ni aucun compte de démonstration ne doit exister."""
    ids = [c["id"] for c in await db.clinic_tenants.find({"is_demo": True}, {"id": 1}).to_list(50)]
    users = await db.users.find({"email": {"$in": list(DEMO_CLINIC_EMAILS)}}, {"_id": 1}).to_list(50)
    if not ids and not users:
        return
    for coll in ("clinic_members", "clinic_invites", "clinic_audit", "clinic_visits", "clinic_catalog", "clinic_requests",
                 "clinic_dispatches", "clinic_consults", "clinic_vitals", "clinic_alerts"):
        await db[coll].delete_many({"clinic_id": {"$in": ids}})
    uids = [str(u["_id"]) for u in users]
    await db.clinic_members.delete_many({"user_id": {"$in": uids}})
    await db.admin_users.delete_many({"user_id": {"$in": uids}})
    await db.clinic_tenants.delete_many({"id": {"$in": ids}})
    await db.users.delete_many({"_id": {"$in": [u["_id"] for u in users]}})
    logger.info("Cliniques de démonstration supprimées hors aperçu : %d cliniques, %d comptes", len(ids), len(users))
