"""Iter43 UI helper: python _ui_iter43.py setup|tokens|report <pid>|teardown
setup: TEST patient + ARRIVED appt for dr.diallo, AI global+doctor ON (terms NOT accepted), backup of AI state."""
import json
import os
import pickle
import sys
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa
from auth import create_access_token, create_refresh_token  # noqa
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
BK = "/tmp/iter43_backup.pkl"
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
prof = db.doctors.find_one({"user_id": str(doc["_id"])})
cmd = sys.argv[1]

if cmd == "setup":
    now = datetime.now(timezone.utc)
    if not os.path.exists(BK):
        pickle.dump({"settings": db.ai_settings.find_one({"_id": "global"}), "ai": prof.get("ai"), "tpl": prof.get("report_templates"),
                     "terms": doc.get("ai_terms_accepted_at"), "start": now.isoformat(),
                     "slot_ids": [s["id"] for s in db.slots.find({"doctor_id": prof["id"]}, {"id": 1})]}, open(BK, "wb"))
    pid = ObjectId()
    db.users.insert_one({"_id": pid, "email": f"test_i43ui_{uuid.uuid4().hex[:6]}@example.com", "name": "TEST Fatou Bangoura", "role": "patient",
                         "phone": "+224621445566", "token_version": 0, "birth_date": "1998-02-01", "created_at": now.isoformat()})
    aid = f"test-{uuid.uuid4()}"
    db.appointments.insert_one({"id": aid, "doctor_id": prof["id"], "doctor_name": prof["name"], "patient_id": str(pid),
                                "patient_name": "TEST Fatou Bangoura", "patient_phone": "+224621445566", "date": now.strftime("%Y-%m-%d"),
                                "start_time": "00:00", "status": "ARRIVED", "type": "WALK_IN", "mode": "IN_PERSON", "fee_gnf": 150000,
                                "created_at": now.isoformat()})
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": True}}, upsert=True)
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"ai": {"enabled": True, "quota": 50}}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": {"ai_terms_accepted_at": ""}})
    print(json.dumps({"pid": str(pid), "appt": aid}))
elif cmd == "tokens":
    out = {}
    for e in ["dr.diallo@keneya.gn"] + sys.argv[2:]:
        u = db.users.find_one({"email": e}) or db.users.find_one({"_id": ObjectId(e)})
        out[e] = [create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)),
                  create_refresh_token(str(u["_id"]), u.get("token_version", 0)), str(u["_id"])]
    print(json.dumps(out))
elif cmd == "state":
    pid = sys.argv[2]
    print(json.dumps({"reports": list(db.medical_reports.find({"patient_id": pid}, {"_id": 0, "id": 1, "status": 1, "version": 1, "ai_generated": 1, "kind": 1})),
                      "appts": list(db.appointments.find({"patient_id": pid}, {"_id": 0, "id": 1, "type": 1, "status": 1, "date": 1, "start_time": 1, "fee_gnf": 1, "payment_status": 1})),
                      "usage": db.ai_usage.count_documents({"doctor_user_id": str(doc["_id"])})}, default=str))
elif cmd == "token_for_appt":
    import secrets, hashlib  # noqa
    t = secrets.token_urlsafe(24)
    db.appointments.update_one({"id": sys.argv[2]}, {"$set": {"manage_token_hash": hashlib.sha256(t.encode()).hexdigest()}})
    print(t)
else:
    b = pickle.load(open(BK, "rb"))
    pids = [str(u["_id"]) for u in db.users.find({"email": {"$regex": "^test_i43ui_"}}, {"_id": 1})]
    booked = [a["slot_id"] for a in db.appointments.find({"patient_id": {"$in": pids}, "slot_id": {"$ne": None}})]
    db.slots.update_many({"id": {"$in": booked}}, {"$set": {"is_booked": False}})
    for c in ("appointments", "medical_reports", "record_access_log", "patient_records", "consultations", "prescriptions",
              "notifications", "walkin_codes", "invoices"):
        db[c].delete_many({"patient_id": {"$in": pids}})
    db.notifications.delete_many({"user_id": {"$in": pids}})
    db.users.delete_many({"email": {"$regex": "^test_i43ui_"}})
    db.ai_usage.delete_many({"at": {"$gte": b["start"]}})
    horizon = (datetime.now(timezone.utc) + timedelta(days=28)).strftime("%Y-%m-%d")
    db.slots.delete_many({"doctor_id": prof["id"], "date": {"$gt": horizon}, "is_booked": False, "id": {"$nin": b["slot_ids"]}})
    if b["settings"]:
        db.ai_settings.replace_one({"_id": "global"}, b["settings"])
    else:
        db.ai_settings.delete_one({"_id": "global"})
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"ai": b["ai"]}} if b["ai"] else {"$unset": {"ai": ""}})
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"report_templates": b["tpl"]}} if b["tpl"] else {"$unset": {"report_templates": ""}})
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"ai_terms_accepted_at": b["terms"]}} if b["terms"] else {"$unset": {"ai_terms_accepted_at": ""}})
    os.remove(BK)
    print("teardown ok", len(pids))
