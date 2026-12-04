"""Iter36 UI setup/teardown: python _ui_iter36.py setup|teardown"""
import os
import sys
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa
from auth import create_access_token  # noqa
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
AE = "test_iter36_uiadmin@keneya.gn"
MFA = {"mfa_enabled": "", "mfa_secret": "", "mfa_secret_pending": "", "mfa_last_counter": ""}
COMPLETED_APPT = "c6a399ab-b288-4172-93ec-c8c7165a742f"


def tok(u):
    return create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))


if sys.argv[1] == "setup":
    db.users.update_one({"email": "dr.diallo@keneya.gn"}, {"$set": {"mfa_enabled": True}})
    if not db.users.find_one({"email": AE}):
        aid = db.users.insert_one({"email": AE, "name": "TEST UI Admin", "role": "admin", "mfa_enabled": True, "token_version": 0}).inserted_id
        db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": AE, "first_name": "TEST", "last_name": "Admin",
                                   "role": "ADMIN_STAFF", "is_active": True})
    for e in ("patient@keneya.gn", "dr.diallo@keneya.gn", AE):
        print(e, tok(db.users.find_one({"email": e})))
else:
    u = db.users.find_one({"email": AE})
    if u:
        db.admin_users.delete_many({"user_id": str(u["_id"])})
        db.users.delete_one({"_id": u["_id"]})
    db.users.update_one({"email": "dr.diallo@keneya.gn"}, {"$unset": MFA})
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    db.subscriptions.delete_many({"user_id": str(doc["_id"])})
    db.reviews.delete_many({"appointment_id": {"$in": [COMPLETED_APPT, "675ecae1-a3e9-4308-82f8-0fb137837028", "4bf93287-1da2-4eec-a56e-55e5c130bbae"]}})
    db.appointments.update_many({"patient_id": str(db.users.find_one({"email": "patient@keneya.gn"})["_id"])}, {"$unset": {"reviewed": ""}})
    db.doctors.update_many({}, {"$set": {"rating_avg": None, "review_count": 0}})
    db.users.update_one({"email": "patient@keneya.gn"}, {"$unset": {"notify_channel": ""}})
    print("teardown done; reviews left:", db.reviews.count_documents({}))
