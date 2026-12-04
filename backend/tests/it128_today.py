# Iteration 128: read-only view of barry's today appts/visits (customer case check)
import os
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
D = "2026-12-01"
for a in db.appointments.find({"doctor_id": "8dedf8ac-b277-4260-8f3b-7315612070c1", "date": D}, {"_id": 0, "id": 1, "start_time": 1, "status": 1, "patient_name": 1}):
    print("APPT", a)
for v in db.clinic_visits.find({}, {"_id": 0, "id": 1, "status": 1, "patient_name": 1, "date": 1, "appointment_id": 1, "kind": 1}):
    print("VISIT", v)
