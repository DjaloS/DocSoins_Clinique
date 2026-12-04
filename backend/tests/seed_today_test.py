# Seed / cleanup TEST_ appointments for today for dr.diallo (DocSoins Today view tests)
import os, sys, uuid
from datetime import datetime, timezone
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from auth import create_access_token

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
u = db.users.find_one({"email": "dr.diallo@keneya.gn"})
doc = db.doctors.find_one({"user_id": str(u["_id"])})
pat = db.users.find_one({"email": "patient@keneya.gn"})
today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
mode = sys.argv[1]

if mode == "token":
    db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    print(create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
elif mode == "seed":
    for st, t in [("CONFIRMED", "23:00"), ("ARRIVED", "22:30"), ("COMPLETED", "08:00"), ("CANCELLED", "09:00")]:
        db.appointments.insert_one({
            "id": f"test-{st.lower()}-{uuid.uuid4().hex[:6]}", "slot_id": f"TEST_slot_{st}", "doctor_id": doc["id"],
            "doctor_name": doc["name"], "patient_id": str(pat["_id"]), "patient_name": f"TEST_{st.capitalize()} Patient",
            "patient_phone": pat.get("phone"), "date": today, "start_time": t, "end_time": t, "mode": "IN_PERSON",
            "reason": f"TEST_ motif {st}", "status": st, "online_payment_required": False, "fee_gnf": 0,
            "payment_status": "PENDING", "invoice_id": None, "booked_by": "doctor", "test_marker": "TEST_",
            "created_at": datetime.now(timezone.utc).isoformat()})
    print("seeded")
elif mode == "list":
    print("doctor_id", doc["id"], "today", today, "now", datetime.now(timezone.utc).isoformat())
    for a in db.appointments.find({"doctor_id": doc["id"], "date": today}, {"_id": 0, "id": 1, "status": 1, "patient_name": 1, "start_time": 1}):
        print(a)
elif mode == "clean":
    r = db.appointments.delete_many({"test_marker": "TEST_"})
    n = db.notifications.delete_many({"$or": [{"body": {"$regex": "TEST_"}}, {"message": {"$regex": "TEST_"}}, {"title": {"$regex": "TEST_"}}]})
    e = db.email_log.delete_many({"$or": [{"subject": {"$regex": "TEST_"}}, {"body": {"$regex": "TEST_"}}]})
    print("deleted appts", r.deleted_count, "notifs", n.deleted_count, "emails", e.deleted_count)
