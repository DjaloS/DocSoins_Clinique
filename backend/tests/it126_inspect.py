# Inspect TEST_ appointment/visit state for iteration 126 (read-only)
import os, sys, json
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
AID = sys.argv[1] if len(sys.argv) > 1 else "a674e865-4615-4f61-945a-0b08b36556e3"
a = db.appointments.find_one({"id": AID}, {"_id": 0, "id": 1, "status": 1, "patient_id": 1, "start_time": 1, "arrived_at": 1, "invoice_id": 1, "slot_id": 1})
print("APPT", a)
for v in db.clinic_visits.find({"appointment_id": AID}, {"_id": 0, "history": 0}):
    print("VISIT", v)
print("COUNTERS", list(db.counters.find({"_id": {"$regex": "^clinic_visit:.*:261130"}})))
for c in ["clinic_vitals", "clinic_nursing"]:
    if c in db.list_collection_names() and a:
        print(c, db[c].count_documents({"patient_id": a.get("patient_id")}))
