# Iteration 57 UI seed/cleanup (offline queue + refusal): `python iter57_ui_seed.py setup|cleanup|onmg <val>|status <val>|token`
import json
import os
import sys
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
F = "/tmp/iter57_ui.json"


def setup():
    tag = uuid.uuid4().hex[:6]
    now = datetime.now(timezone.utc).isoformat()
    email = f"test_ui57_doc_{tag}@example.com"
    u = db.users.insert_one({"email": email, "name": f"Dr TEST_UI57 {tag}", "role": "doctor", "mfa_enabled": True,
                             "token_version": 0, "account_status": "ACTIVE", "created_at": now}).inserted_id
    did = f"test-ui57-doc-{tag}"
    db.doctors.insert_one({"id": did, "user_id": str(u), "name": f"Dr TEST_UI57 {tag}", "specialty": "Test", "status": "ACTIVE",
                           "is_verified_by_admin": True, "onmg_number": "TEST-ONMG-57"})
    p = db.users.insert_one({"email": f"test_ui57_pat_{tag}@example.com", "name": f"Kadiatou TESTUISOW{tag}", "role": "patient",
                             "walk_in": True, "created_by": str(u), "managed_doctor_id": did, "birth_date": "1985-03-02",
                             "token_version": 0, "created_at": now}).inserted_id
    out = {"tag": tag, "uid": str(u), "email": email, "did": did, "pid": str(p), "pname": f"Kadiatou TESTUISOW{tag}"}
    json.dump(out, open(F, "w"))
    print(json.dumps(out))


def token():
    o = json.load(open(F))
    print(create_access_token(o["uid"], o["email"], "doctor", 0))


def cleanup():
    o = json.load(open(F))
    uids = [o["uid"], o["pid"]]
    print("rx", db.prescriptions.delete_many({"doctor_id": o["uid"]}).deleted_count)
    print("consult", db.consultations.delete_many({"doctor_user_id": o["uid"]}).deleted_count)
    print("records", db.patient_records.delete_many({"patient_id": o["pid"]}).deleted_count)
    print("appts", db.appointments.delete_many({"doctor_id": o["did"]}).deleted_count)
    print("subs", db.subscriptions.delete_many({"$or": [{"user_id": o["uid"]}, {"owner_id": o["uid"]}, {"doctor_user_id": o["uid"]}]}).deleted_count)
    for c in ("admin_audit_logs", "access_logs", "record_access_logs", "record_access_log", "notifications", "drug_favorites", "patient_lookups"):
        n = db[c].delete_many({"$or": [{"actor_id": {"$in": uids}}, {"user_id": {"$in": uids}}, {"patient_id": o["pid"]},
                                       {"doctor_user_id": o["uid"]}]}).deleted_count
        print(c, n)
    print("doctors", db.doctors.delete_many({"id": o["did"]}).deleted_count)
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(x) for x in uids]}}).deleted_count)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "onmg":
        o = json.load(open(F)); db.doctors.update_one({"id": o["did"]}, {"$set": {"onmg_number": sys.argv[2]}}); print("ok")
    elif cmd == "status":
        o = json.load(open(F)); db.doctors.update_one({"id": o["did"]}, {"$set": {"status": sys.argv[2]}}); print("ok")
    else:
        {"setup": setup, "cleanup": cleanup, "token": token}[cmd]()
