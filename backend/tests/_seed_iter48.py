"""Iter48 helper: python _seed_iter48.py seed|clean — TEST_ ARRIVED appt today for Dr Aminata Diallo with patient@keneya.gn."""
import os
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
from pymongo import MongoClient  # noqa

db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
DOC = db.doctors.find_one({"id": "d6347612-2ebc-40d7-9ffa-14bc92d5a583"})
PID = "6ac4fd4ce5d11ff0620d33e2"
if sys.argv[1] == "seed":
    now = datetime.now(timezone.utc)
    aid = f"test-i48-{uuid.uuid4().hex[:8]}"
    db.appointments.insert_one({"id": aid, "doctor_id": DOC["id"], "doctor_name": DOC["name"], "patient_id": PID,
                                "patient_name": "Aboubacar Sylla", "date": now.strftime("%Y-%m-%d"), "start_time": "00:05",
                                "end_time": "00:20", "status": "ARRIVED", "type": "WALK_IN", "mode": "IN_PERSON", "fee_gnf": 50000,
                                "payment_status": "PENDING", "test_marker": "TEST_i48", "created_at": now.isoformat()})
    print(aid)
else:
    ids = [a["id"] for a in db.appointments.find({"test_marker": "TEST_i48"}, {"id": 1})]
    c = db.consultations.delete_many({"appointment_id": {"$in": ids}})
    a = db.appointments.delete_many({"test_marker": "TEST_i48"})
    print("appts", a.deleted_count, "consultations", c.deleted_count)
