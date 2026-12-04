import os, sys
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
from pymongo import MongoClient
from datetime import datetime, timezone
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
print("now", datetime.now(timezone.utc))
for d in db.doctors.find({}, {"_id": 0, "id": 1, "name": 1, "status": 1, "is_verified_by_admin": 1, "consultation_fee_gnf": 1, "photo_url": 1, "rating": 1, "rating_avg": 1, "review_count": 1, "user_id": 1}):
    d["photo_url"] = bool(d.get("photo_url"))
    print(d)
print("reviews", db.reviews.count_documents({}))
print("admin_users", list(db.admin_users.find({}, {"_id": 0})))
u = db.users.find_one({"email": "patient@keneya.gn"})
print("patient", {k: u.get(k) for k in ("notify_channel", "phone", "birth_date", "name")})
print("appts patient", [(a["id"], a["status"], a["doctor_id"], a.get("slot_id")) for a in db.appointments.find({"patient_id": str(u["_id"])})][:10])
d = db.users.find_one({"email": "dr.diallo@keneya.gn"})
print("doc user", d["_id"], d.get("mfa_enabled"), d.get("account_status"))
print("subs", list(db.subscriptions.find({}, {"_id": 0})))
print("waitlist", db.waitlist.count_documents({"active": True}))
