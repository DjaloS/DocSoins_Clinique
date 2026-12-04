# Snapshot of barry's customer case (read-only) for iteration 126
import os, sys, json
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
u = db.users.find_one({"email": "barry.medecin@atlantique.gn"})
d = db.doctors.find_one({"user_id": str(u["_id"])})
print("barry doctor id", d.get("id"), "clinic", d.get("clinic_id"))
for a in db.appointments.find({"doctor_id": d["id"], "date": {"$gte": "2026-11-30"}}, {"_id": 0, "id": 1, "date": 1, "time": 1, "status": 1, "patient_name": 1, "arrived_at": 1, "patient_id": 1}).sort([("date", 1), ("time", 1)]):
    print("APPT", a)
for v in db.clinic_visits.find({"$or": [{"doctor_id": d["id"]}, {"doctor_user_id": str(u["_id"])}], "created_at": {"$gte": "2026-11-29"}}, {"_id": 0, "id": 1, "status": 1, "appointment_id": 1, "patient_name": 1, "sent_to_nurse_at": 1, "appointment_ids": 1}):
    print("VISIT", v)
print("counts", {c: db[c].count_documents({}) for c in ["appointments", "clinic_visits", "notifications", "patients", "clinic_vitals"] if c in db.list_collection_names()})
for e in ["test-medecin@docsoins.test", "test-secretaire@docsoins.test"]:
    x = db.users.find_one({"email": e})
    print(e, bool(x), x and x.get("clinic_id"), x and x.get("role"))
print("sylla", {k: v for k, v in db.users.find_one({"email": "sylla@atlantique.gn"}).items() if k in ("role", "clinic_role", "permissions", "clinic_roles")})
