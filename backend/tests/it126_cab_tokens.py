# Tokens for the Cabinet TEST accounts (no setup / no write) -> /tmp/cab_tokens.json
import os, sys, json
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
import auth
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
out = {}
for e in ["test-medecin@docsoins.test", "test-secretaire@docsoins.test"]:
    u = db.users.find_one({"email": e})
    v = u.get("token_version", 0)
    out[e] = {"access": auth.create_access_token(str(u["_id"]), e, u["role"], v), "refresh": auth.create_refresh_token(str(u["_id"]), v)}
d = db.doctors.find_one({"id": "TEST-doctor"}, {"_id": 0, "id": 1, "clinic_id": 1})
print(d, db.clinic_members.count_documents({"user_id": {"$in": [str(db.users.find_one({"email": "test-medecin@docsoins.test"})["_id"])]}}))
print("TEST-doctor today appts", list(db.appointments.find({"doctor_id": "TEST-doctor", "date": "2026-11-30"}, {"_id": 0, "id": 1, "start_time": 1, "status": 1, "patient_name": 1})))
json.dump(out, open("/tmp/cab_tokens.json", "w"))
print("ok")
