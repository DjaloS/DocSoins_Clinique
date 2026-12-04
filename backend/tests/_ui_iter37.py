"""Iter37 UI setup/teardown: python _ui_iter37.py setup|teardown"""
import os
import sys
from datetime import datetime, timezone
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa
from auth import create_access_token  # noqa
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
OLD_APPT = "TEST_iter37_old_completed"
MARIAMA = "0c485e68-b77c-40e5-8703-c0270393a379"


def tok(u):
    return create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))


pat = db.users.find_one({"email": "patient@keneya.gn"})
if sys.argv[1] == "setup":
    if not db.appointments.find_one({"id": OLD_APPT}):
        db.appointments.insert_one({"id": OLD_APPT, "patient_id": str(pat["_id"]), "patient_name": pat["name"], "doctor_id": MARIAMA,
                                    "doctor_name": "Dr. Mariama Diallo", "slot_id": "TEST_none", "date": "2020-01-02", "start_time": "09:00",
                                    "end_time": "09:30", "status": "COMPLETED", "mode": "IN_PERSON",
                                    "created_at": datetime.now(timezone.utc).isoformat()})
    print("patient", tok(pat))
else:
    db.reviews.delete_many({"appointment_id": OLD_APPT})
    db.appointments.delete_one({"id": OLD_APPT})
    db.doctors.update_one({"id": MARIAMA}, {"$set": {"rating_avg": None, "review_count": 0}})
    print("teardown done; reviews left:", db.reviews.count_documents({}))
