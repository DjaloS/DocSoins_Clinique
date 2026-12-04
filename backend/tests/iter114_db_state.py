# Helper (iteration 114): inspect DB state for demo doctor (appointments today, non-demo consultations, invoices)
import os, sys
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
prof = db.doctors.find_one({"user_id": str(doc["_id"])}) or {}
did = prof.get("id")
print("today", today, "doctor_user", doc["_id"], "doctor_id", did, "sig", bool(doc.get("signature_png")), bool(prof.get("signature_png")))
for a in db.appointments.find({"doctor_id": did, "date": today}, {"_id": 0, "id": 1, "patient_name": 1, "patient_id": 1, "start_time": 1, "status": 1, "payment_status": 1, "fee_gnf": 1, "is_demo_data": 1, "paid_gnf": 1, "invoice_id": 1}):
    print("APPT", a)
for c in db.consultations.find({"doctor_user_id": str(doc["_id"])}, {"_id": 0, "id": 1, "patient_id": 1, "started_at": 1, "finished_at": 1, "is_demo_data": 1, "appointment_id": 1, "client_ref": 1, "status": 1, "prescriptions": 1}):
    print("CONS", {k: (v if k != "prescriptions" else [p.get("code") for p in v or []]) for k, v in c.items()})
for i in db.invoices.find({"doctor_id": did, "date": today}, {"_id": 0, "id": 1, "patient_name": 1, "amount_gnf": 1, "partial": 1, "appointment_id": 1, "is_demo_data": 1, "created_at": 1}):
    print("INV", i)
for d in db.consult_drafts.find({"doctor_user_id": str(doc["_id"])}, {"_id": 0, "patient_id": 1, "patient_name": 1, "started_at": 1, "step": 1}):
    print("DRAFT", d)
