"""Seed des données de démonstration (utilisateurs, médecins, créneaux)."""
import os
import uuid
import logging
from datetime import datetime, timezone, timedelta

from database import db
from bson import ObjectId
from auth import hash_password, verify_password
from routers.team import ensure_super_admin

logger = logging.getLogger(__name__)

SPECIALTIES_DISTRICTS = [
    ("Dr Mariama Diallo", "Médecine Générale", "Kaloum", "female", 150000, 4.8, True, True),
    ("Dr Ibrahima Sow", "Cardiologie", "Dixinn", "male", 350000, 4.9, True, False),
    ("Dr Fatoumata Camara", "Pédiatrie", "Ratoma", "female", 200000, 4.7, False, False),
    ("Dr Mamadou Bah", "Dermatologie", "Matam", "male", 250000, 4.6, True, True),
    ("Dr Aissata Barry", "Gynécologie-Obstétrique", "Matoto", "female", 300000, 4.9, True, True),
    ("Dr Ousmane Condé", "Traumatologie", "Kipé", "male", 280000, 4.5, False, False),
    ("Dr Hadja Touré", "Ophtalmologie", "Nongo", "female", 220000, 4.7, True, False),
    ("Dr Sékou Keïta", "Neurologie", "Landréah", "male", 400000, 4.8, True, True),
]

PHOTOS = {
    "female": [
        "https://images.unsplash.com/photo-1536064479547-7ee40b74b807?crop=entropy&cs=srgb&fm=jpg&w=400&q=80",
        "https://images.unsplash.com/photo-1594824476967-48c8b964273f?crop=entropy&cs=srgb&fm=jpg&w=400&q=80",
    ],
    "male": [
        "https://images.unsplash.com/photo-1612349317150-e413f6a5b16d?crop=entropy&cs=srgb&fm=jpg&w=400&q=80",
        "https://images.unsplash.com/photo-1582750433449-648ed127bb54?crop=entropy&cs=srgb&fm=jpg&w=400&q=80",
    ],
}


async def _ensure_user(email, password, name, role, phone=None):
    existing = await db.users.find_one({"email": email})
    if existing:
        if not existing.get("password_changed_at") and not verify_password(password, existing["password_hash"]):
            await db.users.update_one({"email": email}, {"$set": {"password_hash": hash_password(password)}})
        return str(existing["_id"])
    res = await db.users.insert_one({
        "email": email, "password_hash": hash_password(password), "name": name,
        "role": role, "phone": phone, "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return str(res.inserted_id)


async def seed_users() -> str:
    admin_email = os.environ["ADMIN_EMAIL"]
    admin = await db.users.find_one({"email": admin_email})
    if admin:
        admin_id = str(admin["_id"])
    else:
        # Compte propriétaire sans mot de passe : création via le lien envoyé depuis /admin/connexion.
        now = datetime.now(timezone.utc).isoformat()
        res = await db.users.insert_one({"email": admin_email, "password_hash": None, "name": "Souleymane Diallo", "role": "admin",
                                         "token_version": 0, "password_changed_at": now, "created_at": now})
        admin_id = str(res.inserted_id)
    await ensure_super_admin(admin_id, admin_email)
    from demo import demo_enabled
    if not demo_enabled(None):  # production : aucun compte ni donnée de démonstration
        return None
    pwd = os.environ["SEED_USER_PASSWORD"]
    doctor_user_id = await _ensure_user("dr.diallo@keneya.gn", pwd, "Dr Mariama Diallo", "doctor", "+224620000001")
    await _ensure_user("secretariat@keneya.gn", pwd, "Secrétariat Cabinet", "secretary", "+224620000002")
    await _ensure_user("patient@keneya.gn", pwd, "Aboubacar Sylla", "patient", "+224620000003")
    await db.users.update_one({"email": "patient@keneya.gn", "birth_date": {"$exists": False}}, {"$set": {"birth_date": "1990-05-14"}})
    await db.users.update_one({"email": "secretariat@keneya.gn", "team_owner_id": {"$exists": False}}, {"$set": {"team_owner_id": doctor_user_id}})
    await db.secretariat_options.update_one({"owner_id": doctor_user_id}, {"$setOnInsert": {"owner_id": doctor_user_id, "enabled": True, "seats": 2,
                                                                                          "start_date": None, "end_date": None}}, upsert=True)
    return doctor_user_id


def _doctor_doc(i: int, row: tuple, photo: str, doctor_user_id: str) -> dict:
    name, spec, district, _gender, fee, rating, approved, active = row
    return {
        "id": str(uuid.uuid4()), "user_id": doctor_user_id if i == 0 else None,
        "name": name, "specialty": spec, "district": district,
        "address": f"Clinique {district}, Conakry",
        "bio": f"{spec} expérimenté(e) exerçant à {district}, Conakry. Membre de l'Ordre National des Médecins de Guinée.",
        "photo_url": photo, "consultation_fee_gnf": fee, "languages": ["Français", "Soussou", "Pular"],
        "rating_avg": None, "review_count": 0, "is_telemed_approved": approved, "telemed_active_by_user": active,
        "is_demo": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


async def seed_doctors(doctor_user_id: str) -> None:
    counters = {"female": 0, "male": 0}
    docs = []
    for i, row in enumerate(SPECIALTIES_DISTRICTS):
        gender = "female" if row[3] == "female" else "male"
        photo = PHOTOS[gender][counters[gender] % len(PHOTOS[gender])]
        counters[gender] += 1
        docs.append(_doctor_doc(i, row, photo, doctor_user_id))
    await db.doctors.insert_many(docs)


def _day_slots(doctor_id: str, date_str: str) -> list[dict]:
    out = []
    for m in range(9 * 60, 16 * 60, 30):
        out.append({"id": str(uuid.uuid4()), "doctor_id": doctor_id, "date": date_str,
                    "start_time": f"{m // 60:02d}:{m % 60:02d}",
                    "end_time": f"{(m + 30) // 60:02d}:{(m + 30) % 60:02d}", "is_booked": False})
    return out


async def seed_slots() -> None:
    # Créneaux pour les 7 prochains jours (09:00 -> 16:00, pas de 30 min), uniquement pour le compte de test relié
    today = datetime.now(timezone.utc).date()
    slots = []
    for d in await db.doctors.find({"user_id": {"$ne": None}}, {"_id": 0, "id": 1}).to_list(50):
        for day in range(1, 8):
            slots.extend(_day_slots(d["id"], (today + timedelta(days=day)).strftime("%Y-%m-%d")))
    if slots:
        await db.slots.insert_many(slots)


async def seed_all() -> None:
    from clinic_demo import seed_demo_clinics
    await seed_demo_clinics()
    await _purge_demo_accounts()
    await _purge_orphans()
    doctor_user_id = await seed_users()
    if doctor_user_id and not await db.doctors.find_one({"user_id": doctor_user_id}):  # profil démo recréé si absent (aperçu)
        doc = _doctor_doc(0, ("Dr Mariama Diallo", "Médecin généraliste", "Kaloum", "female", 150000, None, True, True), PHOTOS["female"][0], doctor_user_id)
        await db.doctors.insert_one({**doc, "phone": "+224 620 00 00 01", "is_verified_by_admin": True, "status": "ACTIVE"})
        await db.users.update_one({"_id": ObjectId(doctor_user_id)}, {"$set": {"doctor_id": doc["id"]}})
        await seed_slots()
    if doctor_user_id:
        await _ensure_demo_clinic(doctor_user_id)
    await _hide_demo_doctors()
    await _purge_examples()
    from routers.search import migrate_specialties
    await migrate_specialties()
    from routers.doctors import migrate_phone_rule, migrate_cities
    await migrate_phone_rule()
    await migrate_cities()
    # Médecins historiques (sans statut) = déjà vérifiés
    await db.doctors.update_many({"is_verified_by_admin": {"$exists": False}, "status": {"$nin": ["PENDING", "REJECTED"]}},
                                 {"$set": {"is_verified_by_admin": True}})
    await db.doctors.update_many({"is_verified_by_admin": {"$exists": False}}, {"$set": {"is_verified_by_admin": False}})


_KEEP_COLLECTIONS = {"users", "drug_catalog", "drug_catalog_meta", "icd10", "settings", "app_settings", "plan_settings", "cron_runs",
                     "webhook_events", "login_attempts", "password_reset_requests", "ai_settings", "ai_settings_log", "doctors", "clinics"}
_LINK_FIELDS = ("user_id", "patient_id", "doctor_id", "doctor_user_id", "owner_id", "actor_id", "created_by", "sent_by", "by")


async def _purge_demo_accounts():
    """Hors aperçu (production) : supprime les comptes de démonstration recopiés et toutes leurs données, à chaque démarrage."""
    from demo import DEMO_EMAILS, demo_enabled
    if demo_enabled(None):
        return
    users = await db.users.find({"email": {"$in": list(DEMO_EMAILS)}}, {"_id": 1}).to_list(10)
    if not users:
        return
    uids = [str(u["_id"]) for u in users]
    docs = await db.doctors.find({"user_id": {"$in": uids}}, {"id": 1, "clinic_id": 1}).to_list(10)
    ids = uids + [d["id"] for d in docs]
    for c in await db.list_collection_names():
        if c not in _KEEP_COLLECTIONS:
            await db[c].delete_many({"$or": [{f: {"$in": ids}} for f in _LINK_FIELDS]})
    clinic_ids = [d["clinic_id"] for d in docs if d.get("clinic_id")]
    if clinic_ids and not await db.doctors.count_documents({"clinic_id": {"$in": clinic_ids}, "user_id": {"$nin": uids}}):
        await db.clinics.delete_many({"id": {"$in": clinic_ids}})
    await db.doctors.delete_many({"user_id": {"$in": uids}})
    await db.users.delete_many({"_id": {"$in": [u["_id"] for u in users]}})
    logger.info("Comptes de démonstration supprimés hors aperçu : %d", len(users))


_ORPHAN_FIELDS = ("user_id", "patient_id", "doctor_id", "doctor_user_id", "owner_id")


async def _purge_orphans():
    """Hors aperçu, une seule fois : supprime les données recopiées de l'aperçu liées à un compte ou un médecin absent.
    Une seule exécution : l'historique comptable des futurs comptes supprimés n'est jamais effacé automatiquement."""
    from demo import demo_enabled
    if demo_enabled(None) or await db.settings.find_one({"key": "orphans_purged_v1"}):
        return
    await db.doctors.delete_many({"is_demo": True})
    valid = {str(u["_id"]) async for u in db.users.find({}, {"_id": 1})}
    valid |= {d["id"] async for d in db.doctors.find({}, {"id": 1})}
    total = 0
    for c in await db.list_collection_names():
        if c in _KEEP_COLLECTIONS:
            continue
        q = {"$or": [{f: {"$exists": True, "$nin": [None, ""] + list(valid)}} for f in _ORPHAN_FIELDS]}
        total += (await db[c].delete_many(q)).deleted_count
    used = await db.doctors.distinct("clinic_id")
    total += (await db.clinics.delete_many({"name": "Centre Médical de Kaloum", "id": {"$nin": used}})).deleted_count
    await db.settings.insert_one({"key": "orphans_purged_v1", "deleted": total, "at": datetime.now(timezone.utc).isoformat()})
    if total:
        logger.info("Données orphelines supprimées hors aperçu : %d", total)


async def _hide_demo_doctors():
    """Profils de démonstration : retirés de l'annuaire public (is_demo), créneaux libres supprimés sauf compte de test."""
    names = [r[0] for r in SPECIALTIES_DISTRICTS]
    await db.doctors.update_many({"name": {"$in": names}}, {"$set": {"is_demo": True}})
    orphan = await db.doctors.distinct("id", {"is_demo": True, "user_id": None})
    await db.slots.delete_many({"doctor_id": {"$in": orphan}, "is_booked": False})


async def _purge_examples():
    """Supprime les fiches d'exemple sans compte (et leurs créneaux / RDV) et les établissements d'exemple."""
    ids = await db.doctors.distinct("id", {"is_demo": True, "user_id": None})
    if ids:
        await db.slots.delete_many({"doctor_id": {"$in": ids}})
        await db.appointments.delete_many({"doctor_id": {"$in": ids}})
        await db.doctors.delete_many({"id": {"$in": ids}})
    await db.clinics.delete_many({"is_demo": True})


async def _ensure_demo_clinic(doctor_user_id: str):
    """Cabinet de démonstration : rattache Dr Diallo et le secrétariat démo."""
    if await db.clinics.count_documents({}) > 0:
        return
    clinic_id = str(uuid.uuid4())
    await db.clinics.insert_one({
        "id": clinic_id, "name": "Centre Médical de Kaloum", "quartier": "Boulbinet", "commune": "Kaloum",
        "ville": "Conakry", "phone": "+224620000002", "email": "", "approval_number": "",
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    await db.doctors.update_one({"user_id": doctor_user_id}, {"$set": {"clinic_id": clinic_id}})
    await db.users.update_one({"email": "secretariat@keneya.gn"}, {"$set": {"clinic_id": clinic_id}, "$unset": {"doctor_ids": ""}})
