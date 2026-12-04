# Iteration 89 (SEO Guinée) : médecins visibles TEST-seo-* (villes variées) + 1 compte médecin pour « Mon cabinet ».
# `python tests/iter89_seo_seed.py setup|cleanup` ; setup affiche les cookies JSON du médecin TEST-seo-1.
import json
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token, create_refresh_token, hash_password  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL = "test-seo-medecin@docsoins.test"
SCHED = {"duration": 30, "days": {str(i): ([["09:00", "16:00"]] if i < 5 else []) for i in range(7)}, "closed_dates": []}
DOCS = [  # id, nom, spécialité, ville, quartier
    ("TEST-seo-1", "Dr TEST-Seo Barry", "Pédiatre", "Labé", "Centre-ville"),
    ("TEST-seo-2", "Dr TEST-Seo Sow", "Pédiatre", "Labé", "Tata"),
    ("TEST-seo-3", "Dr TEST-Seo Kaba", "Cardiologue", "Kankan", "Salamani"),
    ("TEST-seo-4", "Dr TEST-Seo Camara", "Pédiatre", "Conakry", "Ratoma"),
    ("TEST-seo-5", "Dr TEST-Seo Guilavogui", "Gynécologue", "N'Zérékoré", "Mohomou"),
]


def setup():
    now = datetime.now(timezone.utc).isoformat()
    db.users.update_one({"email": EMAIL}, {"$set": {"name": DOCS[0][1], "role": "doctor", "account_status": "ACTIVE", "password_hash": hash_password("TestSeo2026!x"),
                                                    "mfa_enabled": True, "token_version": 0, "created_at": now, "iter89": True}}, upsert=True)
    u = db.users.find_one({"email": EMAIL})
    for i, (did, name, spec, city, dist) in enumerate(DOCS):
        db.doctors.update_one({"id": did}, {"$set": {"user_id": str(u["_id"]) if i == 0 else f"TEST-seo-nouser-{i}", "name": name, "specialty": spec, "city": city,
                                                     "district": dist, "address": f"TEST rue {i}, {dist}", "phone": f"+224 620 11 22 3{i}",
                                                     "consultation_fee_gnf": 150000, "schedule": SCHED, "status": "ACTIVE", "is_verified_by_admin": True,
                                                     "review_count": 0, "languages": [], "bio": "", "iter89": True, "created_at": now}}, upsert=True)
    v = u.get("token_version", 0)
    print(json.dumps({"access_token": create_access_token(str(u["_id"]), EMAIL, "doctor", v), "refresh_token": create_refresh_token(str(u["_id"]), v)}))


def cleanup():
    ids = [d[0] for d in DOCS]
    u = db.users.find_one({"email": EMAIL})
    print("doctors", db.doctors.delete_many({"id": {"$in": ids}}).deleted_count)
    print("slots", db.slots.delete_many({"doctor_id": {"$in": ids}}).deleted_count)
    if u:
        uid = str(u["_id"])
        print("subs", db.subscriptions.delete_many({"$or": [{"doctor_user_id": uid}, {"user_id": uid}]}).deleted_count)
        for c in ("sessions", "refresh_tokens", "notifications", "audit_logs", "trusted_devices", "login_events"):
            if c in db.list_collection_names():
                db[c].delete_many({"user_id": uid})
        print("user", db.users.delete_one({"_id": u["_id"]}).deleted_count)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
