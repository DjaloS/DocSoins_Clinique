# Iteration 103 : rdv TEST (médecin TEST-doctor / patient TEST-) pour brouillons, fiche patient, Mes rendez-vous. `python tests/iter103_seed.py setup|clean`
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
STATE = "/tmp/iter103_state.json"


def setup():
    acc = json.load(open("/tmp/test_accounts.json"))
    pat = db.users.find_one({"email": acc["patient"]["email"]})
    now = datetime.now(timezone.utc)
    ids = {}

    def appt(key, days, hhmm, status):
        d = (now + timedelta(days=days)).date().isoformat()
        a = {"id": f"TEST_iter103-{uuid.uuid4()}", "slot_id": None, "doctor_id": "TEST-doctor", "doctor_name": "Dr TEST-Medecin Bah",
             "patient_id": str(pat["_id"]), "patient_name": pat["name"], "patient_phone": pat.get("phone"), "date": d,
             "start_time": hhmm, "end_time": hhmm[:3] + "30", "mode": "IN_PERSON", "reason": "Consultation", "status": status,
             "fee_gnf": 100000, "payment_status": "PENDING", "booked_by": "patient", "created_at": now.isoformat(), "iter103": True}
        db.appointments.insert_one(dict(a))
        ids[key] = a["id"]
    appt("today", 0, "23:00", "CONFIRMED")
    appt("future", 3, "10:00", "CONFIRMED")
    appt("past_done", -5, "09:00", "COMPLETED")
    appt("past_cancel", -4, "11:00", "CANCELLED")
    appt("past_noshow", -3, "12:00", "NO_SHOW")
    st = {"appts": ids, "patient_id": str(pat["_id"]), "doctor_uid": acc["doctor"]["uid"]}
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st, indent=1))


def clean():
    st = json.load(open(STATE))
    r = db.appointments.delete_many({"id": {"$in": list(st["appts"].values())}})
    d = db.consult_drafts.delete_many({"doctor_user_id": st["doctor_uid"], "patient_id": st["patient_id"]})
    print("appts deleted", r.deleted_count, "drafts deleted", d.deleted_count)


if __name__ == "__main__":
    {"setup": setup, "clean": clean}[sys.argv[1]]()
