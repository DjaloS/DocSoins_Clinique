# Iteration 128: list ids of the TEST_ data created on screen (read-only)
import os, re
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
rx = re.compile("^test_", re.I)
for u in db.users.find({"name": rx, "created_at": {"$gte": "2026-12-01T20:4"}}, {"_id": 1, "name": 1, "ds_code": 1, "phone": 1}):
    print("USER", u)
for a in db.appointments.find({"patient_name": rx, "date": "2026-12-01"}, {"_id": 0, "id": 1, "time": 1, "status": 1, "patient_name": 1, "slot_id": 1}):
    print("APPT", a)
for v in db.clinic_visits.find({"patient_name": rx, "date": "2026-12-01"}, {"_id": 0, "id": 1, "status": 1, "patient_name": 1, "appointment_id": 1, "kind": 1, "tracking_number": 1, "direct_to_doctor": 1, "sent_to_nurse_at": 1, "motif": 1, "doctor_user_id": 1}):
    print("VISIT", v)
