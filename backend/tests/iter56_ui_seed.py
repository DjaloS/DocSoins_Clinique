# Iteration 56 UI seed/cleanup helper: `python iter56_ui_seed.py setup` / `python iter56_ui_seed.py cleanup`
import json
import os
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
F = "/tmp/iter56_ui.json"


def setup():
    tag = uuid.uuid4().hex[:6]
    now = datetime.now(timezone.utc).isoformat()
    out = {"tag": tag, "users": [], "doctors": []}
    for k in ("A", "B"):
        u = db.users.insert_one({"email": f"test_ui56_doc{k.lower()}_{tag}@example.com", "name": f"Dr TEST_UI{k}", "role": "doctor",
                                 "mfa_enabled": True, "token_version": 0, "account_status": "ACTIVE", "created_at": now}).inserted_id
        did = f"test-ui56-doc{k.lower()}-{tag}"
        db.doctors.insert_one({"id": did, "user_id": str(u), "name": f"Dr TEST_UI{k}", "specialty": "Test", "status": "ACTIVE",
                               "is_verified_by_admin": True})
        out["users"].append(str(u)); out["doctors"].append(did)
        out[f"token_{k}"] = create_access_token(str(u), f"test_ui56_doc{k.lower()}_{tag}@example.com", "doctor", 0)
    phone = "69" + str(int(tag, 16) % 10**7).zfill(7)
    p = db.users.insert_one({"email": f"test_ui56_pat_{tag}@example.com", "name": f"Mariama TESTUICAMARA", "role": "patient",
                             "phone": f"+224 {phone[:3]} {phone[3:5]} {phone[5:7]} {phone[7:]}", "birth_date": "1990-01-01",
                             "token_version": 0, "created_at": now}).inserted_id
    out["users"].append(str(p)); out["patient_id"] = str(p); out["phone"] = phone; out["email"] = f"test_ui56_pat_{tag}@example.com"
    db.appointments.insert_one({"id": f"test-ui56-appt-{tag}", "doctor_id": out["doctors"][1], "patient_id": str(p), "status": "PAST",
                                "date": "2025-11-01", "start_time": "09:00", "created_at": now})
    json.dump(out, open(F, "w"))
    print(json.dumps(out))


def cleanup():
    out = json.load(open(F))
    from bson import ObjectId
    created = [u["_id"] for u in db.users.find({"created_by": {"$in": out["users"]}}, {"_id": 1})]
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(u) for u in out["users"]] + created}}).deleted_count)
    print("doctors", db.doctors.delete_many({"id": {"$in": out["doctors"]}}).deleted_count)
    print("appts", db.appointments.delete_many({"doctor_id": {"$in": out["doctors"]}}).deleted_count)
    print("lookups", db.patient_lookups.delete_many({"user_id": {"$in": out["users"]}}).deleted_count)
    print("audit", db.admin_audit_logs.delete_many({"actor_id": {"$in": out["users"]}}).deleted_count)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
