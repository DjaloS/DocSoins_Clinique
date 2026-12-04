"""Iter41 UI setup/teardown (care link, MFA trust, step-up, admin AI): python _ui_iter41.py setup|tokens|code <email>|mfa_token|ai <mode>|teardown"""
import hashlib
import json
import os
import pickle
import secrets
import sys
from datetime import datetime, timedelta, timezone

import pyotp
from bson import ObjectId
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa
from auth import create_access_token, create_refresh_token  # noqa
from security import encrypt_data, decrypt_data  # noqa
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
BK = "/tmp/iter41_backup.pkl"
ADM, TDOC, TPAT = "test_iter41_admin@keneya.gn", "test_iter41_doc@keneya.gn", "test_iter41_pat@keneya.gn"
START_FILE = "/tmp/iter41_start.txt"
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
pat = db.users.find_one({"email": "patient@keneya.gn"})
dprof = db.doctors.find_one({"user_id": str(doc["_id"])})
cmd = sys.argv[1]
now = datetime.now(timezone.utc)

if cmd == "setup":
    if not os.path.exists(BK):
        pickle.dump({"sig": dprof.get("signature_png"), "rx": [d["id"] for d in db.prescriptions.find({}, {"id": 1})],
                     "rec": db.patient_records.find_one({"patient_id": str(pat["_id"])}),
                     "log_ids": [d["_id"] for d in db.record_access_log.find({}, {"_id": 1})]}, open(BK, "wb"))
        open(START_FILE, "w").write(now.isoformat())
    if not db.users.find_one({"email": ADM}):
        aid = ObjectId()
        db.users.insert_one({"_id": aid, "email": ADM, "name": "TEST Iter41 Admin", "role": "admin", "mfa_enabled": True,
                             "mfa_secret": encrypt_data(pyotp.random_base32()), "token_version": 0})
        db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": ADM, "role": "SUPER_ADMIN", "is_active": True,
                                   "first_name": "TEST", "last_name": "Admin"})
    if not db.users.find_one({"email": TDOC}):
        db.users.insert_one({"email": TDOC, "name": "TEST Iter41 Doc", "role": "doctor", "mfa_enabled": True,
                             "mfa_secret": encrypt_data(pyotp.random_base32()), "token_version": 0})
    if not db.users.find_one({"email": TPAT}):
        db.users.insert_one({"email": TPAT, "name": "TEST_Urgence Kaba", "role": "patient", "phone": "+224629887766",
                             "birth_date": "1985-05-05", "token_version": 0})
    print("setup ok", str(db.users.find_one({"email": TPAT})["_id"]), dprof["id"])
elif cmd == "tokens":
    out = {}
    for e in ("dr.diallo@keneya.gn", ADM, TDOC, "patient@keneya.gn", TPAT):
        u = db.users.find_one({"email": e})
        out[e] = [create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)),
                  create_refresh_token(str(u["_id"]), u.get("token_version", 0)), str(u["_id"])]
    print(json.dumps(out))
elif cmd == "code":
    u = db.users.find_one({"email": sys.argv[2]})
    db.users.update_one({"_id": u["_id"]}, {"$unset": {"mfa_last_counter": ""}})
    print(pyotp.TOTP(decrypt_data(u["mfa_secret"])).now())
elif cmd == "mfa_token":
    u = db.users.find_one({"email": TDOC})
    t = secrets.token_urlsafe(32)
    db.mfa_challenges.insert_one({"token_hash": hashlib.sha256(t.encode()).hexdigest(), "user_id": str(u["_id"]), "attempts": 0,
                                  "expires_at": (now + timedelta(minutes=5)).isoformat()})
    print(t)
elif cmd == "ai":  # off | on | warn | full
    mode = sys.argv[2]
    db.ai_usage.delete_many({"doctor_user_id": str(doc["_id"]), "test_iter41": True})
    if mode == "off":
        db.ai_settings.delete_many({}); db.doctors.update_one({"id": dprof["id"]}, {"$unset": {"ai": ""}})
    else:
        db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": True}}, upsert=True)
        db.doctors.update_one({"id": dprof["id"]}, {"$set": {"ai": {"enabled": True, "quota": 10}}})
        db.users.update_one({"_id": doc["_id"]}, {"$set": {"ai_terms_accepted_at": now.isoformat()}} if mode != "on" else {"$unset": {"ai_terms_accepted_at": ""}})
        n = {"on": 0, "warn": 8, "full": 10}[mode]
        for _ in range(n):
            db.ai_usage.insert_one({"doctor_user_id": str(doc["_id"]), "doctor_id": dprof["id"], "doctor_name": doc.get("name"), "kind": "dictee",
                                    "at": now.isoformat(), "day": now.strftime("%Y-%m-%d"), "month": now.strftime("%Y-%m"), "est_credits": 0.05, "test_iter41": True})
    print("ai", mode)
else:
    b = pickle.load(open(BK, "rb"))
    start = open(START_FILE).read()
    ids = [str(u["_id"]) for u in db.users.find({"email": {"$in": [ADM, TDOC, TPAT]}})]
    new_rx = [d["id"] for d in db.prescriptions.find({}, {"id": 1}) if d["id"] not in b["rx"]]
    db.prescriptions.delete_many({"id": {"$in": new_rx}})
    db.patient_records.delete_many({"patient_id": {"$in": ids}})
    if b["rec"]:
        db.patient_records.replace_one({"_id": b["rec"]["_id"]}, b["rec"])
    for c in ("record_shares", "emergency_access"):
        db[c].delete_many({"$or": [{"patient_id": {"$in": ids + [str(pat["_id"])]}, "created_at": {"$gte": start}}, {"patient_id": {"$in": ids}}]})
    db.record_access_log.delete_many({"_id": {"$nin": b["log_ids"]}})
    db.trusted_devices.delete_many({"user_id": {"$in": ids + [str(doc["_id"])]}})
    db.mfa_challenges.delete_many({"user_id": {"$in": ids}})
    db.admin_users.delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"email": {"$in": [ADM, TDOC, TPAT]}})
    db.doctors.update_one({"id": dprof["id"]}, {"$set": {"signature_png": b["sig"]}, "$unset": {"ai": ""}})
    db.ai_settings.delete_many({})
    db.ai_usage.delete_many({"$or": [{"test_iter41": True}, {"at": {"$gte": start}}]})
    db.ai_settings_log.delete_many({"at": {"$gte": start}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": {"step_up_until": "", "ai_terms_accepted_at": "", "mfa_last_counter": ""}})
    os.remove(BK); os.remove(START_FILE)
    print("teardown ok; removed rx", len(new_rx))
