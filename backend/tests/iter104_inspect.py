# Iteration 104 : inspection (lecture seule) des données du médecin démo. `python tests/iter104_inspect.py`
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
u = db.users.find_one({"email": "dr.diallo@keneya.gn"})
print("demo doc", u["_id"], u.get("mfa_enabled"), u.get("account_status"))
d = db.doctors.find_one({"user_id": str(u["_id"])})
print("doctor id", d and d["id"])
today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
for a in db.appointments.find({"doctor_id": d["id"], "date": today}, {"_id": 0, "id": 1, "patient_id": 1, "patient_name": 1, "status": 1, "start_time": 1}):
    print("today", a)
print("drafts", list(db.consult_drafts.find({"doctor_user_id": str(u["_id"])}, {"_id": 0, "patient_id": 1, "step": 1})))
p = db.users.find_one({"email": "patient@keneya.gn"})
print("demo patient", p["_id"])
print("sub", db.subscriptions.find_one({"$or": [{"doctor_user_id": str(u["_id"])}, {"user_id": str(u["_id"])}]}, {"_id": 0, "status": 1, "plan_name": 1, "expires_at": 1}))
