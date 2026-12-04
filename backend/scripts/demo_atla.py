# Démo « Clinique Atlantique » (aperçu seulement, refusée si DEMO_MODE n'est pas actif).
# Créer : `cd /app/backend && python scripts/demo_atla.py setup` ; supprimer : `python scripts/demo_atla.py purge`.
import asyncio
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402
from database import db  # noqa: E402
from demo import ATLA_CABINET_ID, ATLA_CLINIC_ID, ATLA_PASSWORD, ATLA_TAG, demo_enabled  # noqa: E402

TAG, CID, PWD = ATLA_TAG, ATLA_CLINIC_ID, ATLA_PASSWORD
# e-mail, nom, rôles, niveau (information seulement : le code n'a pas de notion de responsable)
ACCOUNTS = [
    ("kane@atlantique.gn", "Dr Kane", ["directeur"], "direction"),
    ("sylla@atlantique.gn", "Mme Sylla", ["administratrice"], "direction"),
    ("toure.secretariat@atlantique.gn", "Mariam Touré", ["secretaire"], "responsable"),
    ("camara.secretariat@atlantique.gn", "Fanta Camara", ["secretaire"], "agent"),
    ("bah.infirmerie@atlantique.gn", "Ibrahima Bah", ["infirmier"], "responsable"),
    ("conde.infirmerie@atlantique.gn", "Aminata Condé", ["infirmier"], "agent"),
    ("barry.medecin@atlantique.gn", "Dr Alpha Barry", ["medecin"], "responsable"),
    ("soumah.medecin@atlantique.gn", "Dr Kadiatou Soumah", ["medecin"], "agent"),
    ("keita.labo@atlantique.gn", "Dr Moussa Keita", ["laboratoire"], "responsable"),
    ("diallo.labo@atlantique.gn", "Oumar Diallo", ["laboratoire"], "agent"),
    ("sow.pharmacie@atlantique.gn", "Aïssatou Sow", ["pharmacie"], "responsable"),
    ("cisse.pharmacie@atlantique.gn", "Sékou Cissé", ["pharmacie"], "agent"),
]


async def setup() -> None:
    now = datetime.now(timezone.utc).isoformat()
    await db.clinic_tenants.update_one({"id": CID}, {"$setOnInsert": {
        "id": CID, "name": "Clinique Atlantique", "address": "Kaloum", "city": "Conakry", "country": "Guinée", "timezone": "Africa/Conakry",
        "phone": "", "status": "ACTIVE", "modules": {"lab": True, "nursing": True, "pharmacy": True}, "options": {},
        "billing": {"mode": "pilot", "pilot_until": None}, "demo_tag": TAG, "created_at": now}, "$set": {"district": "Nongo Tady, Ratoma"}}, upsert=True)
    from clinic_catalogs import ensure_catalogs
    await ensure_catalogs(CID)
    pwd = hash_password(PWD)
    for email, name, roles, level in ACCOUNTS:
        await db.users.update_one({"email": email}, {"$set": {"password_hash": pwd, "account_status": "ACTIVE"}, "$setOnInsert": {
            "email": email, "name": name, "role": "clinic", "token_version": 0, "demo_tag": TAG, "active_clinic_id": CID, "created_at": now}}, upsert=True)
        uid = str((await db.users.find_one({"email": email}, {"_id": 1}))["_id"])
        extra = {"can_validate_lab": level == "responsable", "function": "Responsable du laboratoire" if level == "responsable" else "Laborantin"} \
            if "laboratoire" in roles else {"specialty": "Médecin généraliste"} if "medecin" in roles else {}
        await db.clinic_members.update_one({"clinic_id": CID, "user_id": uid}, {"$setOnInsert": {
            "id": f"{CID}-{email.split('@')[0]}", "clinic_id": CID, "user_id": uid, "name": name, "email": email, "roles": roles,
            "status": "ACTIVE", "service_level": level, "demo_tag": TAG, "created_at": now, **extra}}, upsert=True)
    await cabinet(now)
    print("Clinique Atlantique prête :", len(ACCOUNTS), "comptes, mot de passe", PWD)


async def cabinet(now: str) -> None:
    """Cabinet « Clinique Atlantique » : barry = médecin de cabinet, toure = secrétaire de cabinet (ils restent membres de la clinique)."""
    import uuid
    from datetime import timedelta
    addr = {"quartier": "Nongo Tady", "commune": "Ratoma", "ville": "Conakry", "district": "Nongo Tady", "city": "Ratoma",
            "address": "Nongo Tady, Commune de Ratoma, Conakry"}
    await db.clinics.update_one({"id": ATLA_CABINET_ID}, {"$setOnInsert": {"id": ATLA_CABINET_ID, "name": "Clinique Atlantique", "phone": "", "email": "",
                                                                         "approval_number": "", "demo_tag": TAG, "created_at": now}, "$set": addr}, upsert=True)
    barry = await db.users.find_one({"email": "barry.medecin@atlantique.gn"})
    uid = str(barry["_id"])
    await db.users.update_one({"_id": barry["_id"]}, {"$set": {"role": "doctor"}})
    doc = await db.doctors.find_one({"user_id": uid}, {"id": 1})
    if not doc:
        doc = {"id": str(uuid.uuid4()), "user_id": uid, "name": "Dr Alpha Barry", "specialty": "Médecin généraliste", "district": "Nongo Tady",
               "address": "Nongo Tady, Commune de Ratoma, Conakry", "bio": "", "photo_url": None, "consultation_fee_gnf": 150000, "languages": ["Français"],
               "rating_avg": None, "review_count": 0, "is_telemed_approved": False, "telemed_active_by_user": False, "status": "ACTIVE",
               "is_verified_by_admin": True, "onmg_number": "DEMO-ATLA", "clinic_id": ATLA_CABINET_ID, "demo_tag": TAG, "created_at": now}
        await db.doctors.insert_one(dict(doc))
        today = datetime.now(timezone.utc).date()
        await db.slots.insert_many([{"id": str(uuid.uuid4()), "doctor_id": doc["id"], "date": (today + timedelta(days=d)).isoformat(), "start_time": f"{m // 60:02d}:{m % 60:02d}",
                                     "end_time": f"{(m + 30) // 60:02d}:{(m + 30) % 60:02d}", "is_booked": False} for d in range(0, 8) for m in range(9 * 60, 16 * 60, 30)])
    await db.doctors.update_one({"id": doc["id"]}, {"$set": {"district": "Nongo Tady", "address": addr["address"]}})
    await db.users.update_one({"_id": barry["_id"]}, {"$set": {"doctor_id": doc["id"]}})
    await db.users.update_one({"email": "toure.secretariat@atlantique.gn"}, {"$set": {"role": "secretary", "clinic_id": ATLA_CABINET_ID, "team_owner_id": uid}})
    await db.secretariat_options.update_one({"owner_id": uid}, {"$setOnInsert": {"owner_id": uid, "enabled": True, "seats": 2, "start_date": None, "end_date": None}}, upsert=True)


async def purge() -> None:
    uids = [str(u["_id"]) for u in await db.users.find({"demo_tag": TAG}, {"_id": 1}).to_list(50)]
    vids = await db.clinic_visits.distinct("id", {"clinic_id": CID})
    pids = await db.clinic_visits.distinct("patient_id", {"clinic_id": CID})
    for coll in ("clinic_visits", "clinic_requests", "clinic_dispatches", "clinic_consults", "clinic_vitals", "clinic_alerts", "clinic_followups",
                 "clinic_billing", "clinic_members", "clinic_invites", "clinic_catalog", "clinic_counters"):
        await db[coll].delete_many({"clinic_id": CID})
    await db.prescriptions.delete_many({"clinic_id": CID})
    await db.medical_reports.delete_many({"clinic_id": CID})
    await db.appointments.delete_many({"clinic_id": CID})
    await db.notifications.delete_many({"user_id": {"$in": uids}})
    dids = await db.doctors.distinct("id", {"user_id": {"$in": uids}, "demo_tag": TAG})
    await db.slots.delete_many({"doctor_id": {"$in": dids}})
    await db.appointments.delete_many({"doctor_id": {"$in": dids}})
    await db.doctors.delete_many({"id": {"$in": dids}})
    await db.secretariat_options.delete_many({"owner_id": {"$in": uids}})
    await db.clinics.delete_one({"id": ATLA_CABINET_ID})
    await db.users.delete_many({"demo_tag": TAG})
    await db.clinic_tenants.delete_one({"id": CID})
    print("Démo supprimée. Patients créés à l'accueil (à vérifier avant suppression) :", pids, "visites :", len(vids))


if __name__ == "__main__":
    if not demo_enabled(None):
        sys.exit("Refusé : DEMO_MODE n'est pas actif (production ou base non locale). La démo DEMO-ATLA n'existe qu'en aperçu.")
    asyncio.run(purge() if sys.argv[1:] == ["purge"] else setup())
