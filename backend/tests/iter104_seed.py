# Iteration 104 : rdv TEST_iter104 (aujourd'hui ARRIVED) pour TEST-doctor/TEST-patient et médecin démo/patient démo. `python tests/iter104_seed.py setup|clean`
import json
import os
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
STATE = "/tmp/iter104_state.json"


def setup():
    acc = json.load(open("/tmp/test_accounts.json"))
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    tpat = db.users.find_one({"email": acc["patient"]["email"]})
    ddoc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    dprof = db.doctors.find_one({"user_id": str(ddoc["_id"])})
    dpat = db.users.find_one({"email": "patient@keneya.gn"})
    ids = {}

    def appt(key, did, dname, pat, status, hhmm="23:00", date=today):
        a = {"id": f"TEST_iter104-{uuid.uuid4()}", "slot_id": None, "doctor_id": did, "doctor_name": dname,
             "patient_id": str(pat["_id"]), "patient_name": pat["name"], "patient_phone": pat.get("phone"), "date": date,
             "start_time": hhmm, "end_time": hhmm[:3] + "30", "mode": "IN_PERSON", "reason": "TEST_Consultation", "status": status,
             "fee_gnf": 100000, "payment_status": "PENDING", "booked_by": "patient", "created_at": now.isoformat(), "iter104": True}
        db.appointments.insert_one(dict(a))
        ids[key] = a["id"]
    appt("test_today", "TEST-doctor", "Dr TEST-Medecin Bah", tpat, "ARRIVED")
    appt("test_noshow", "TEST-doctor", "Dr TEST-Medecin Bah", tpat, "NO_SHOW", "12:00", "2025-12-20")
    appt("demo_today", dprof["id"], dprof.get("name") or ddoc["name"], dpat, "ARRIVED")
    st = {"appts": ids, "test_patient_id": str(tpat["_id"]), "test_doctor_uid": acc["doctor"]["uid"],
          "demo_doctor_uid": str(ddoc["_id"]), "demo_patient_id": str(dpat["_id"]), "patient_uid": acc["patient"]["uid"]}
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st, indent=1))


def clean():
    st = json.load(open(STATE))
    r = db.appointments.delete_many({"id": {"$in": list(st["appts"].values())}})
    d1 = db.consult_drafts.delete_many({"doctor_user_id": st["test_doctor_uid"], "patient_id": st["test_patient_id"]})
    d2 = db.consult_drafts.delete_many({"doctor_user_id": st["demo_doctor_uid"], "patient_id": st["demo_patient_id"]})
    c = db.consultations.delete_many({"doctor_user_id": st["test_doctor_uid"], "client_ref": {"$regex": "^TEST_iter104"}})
    print("appts", r.deleted_count, "drafts", d1.deleted_count, d2.deleted_count, "consults", c.deleted_count)


if __name__ == "__main__":
    import sys
    {"setup": setup, "clean": clean}[sys.argv[1]]()
