# Iteration 116: print state of demo doctor's appointments today, signature, drafts (read-only)
import os, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from bson import ObjectId
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"}); uid = str(doc["_id"])
prof = db.doctors.find_one({"user_id": uid}); did = prof["id"]
print("uid", uid, "did", did, "sig", bool(prof.get("signature_png")), bool(doc.get("signature_png")))
day = sys.argv[1] if len(sys.argv) > 1 else "2026-11-19"
for a in db.appointments.find({"doctor_id": did, "date": day}).sort("start_time", 1):
    u = db.users.find_one({"_id": ObjectId(a["patient_id"])}, {"name": 1}) or {}
    print(a["id"], a["start_time"], u.get("name"), a["status"], a.get("payment_status"), a.get("is_demo_data"), a.get("source"), a["patient_id"])
print("drafts", db.consult_drafts.count_documents({"doctor_user_id": uid}))
for c in ("consultations", "invoices", "receipts", "prescriptions", "medical_reports"):
    q = {"created_at": {"$gte": day}, "is_demo_data": {"$ne": True}}
    print(c, db[c].count_documents(q))
