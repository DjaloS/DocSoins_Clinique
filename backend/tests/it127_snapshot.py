# Iteration 127: read-only snapshot of counts/counters/slots (before/after compare)
import os, json, sys
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
cols = sorted(c for c in db.list_collection_names() if c.startswith("clinic") or c in ("appointments", "notifications", "users", "consultations", "slots", "audit_logs", "prescriptions", "patients"))
out = {"counts": {c: db[c].count_documents({}) for c in cols}}
out["counters"] = {d["_id"]: d.get("seq") for d in db.counters.find({"$or": [{"_id": "ds_code"}, {"_id": {"$regex": "261130"}}]})}
u = db.users.find_one({"email": "barry.medecin@atlantique.gn"})
d = db.doctors.find_one({"user_id": str(u["_id"])})
out["barry_doctor"] = d["id"]
out["barry_user"] = str(u["_id"])
out["free_slots_today"] = [(s.get("start_time"), s.get("id")) for s in db.slots.find({"doctor_id": d["id"], "date": "2026-11-30", "is_booked": False})]
json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "/tmp/it127_before.json", "w"), indent=1)
print(json.dumps(out, indent=1))
