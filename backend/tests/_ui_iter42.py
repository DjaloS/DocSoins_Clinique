"""Iter42 UI helper: python _ui_iter42.py setup|tokens|code_for <patient_id>|teardown"""
import json
import os
import pickle
import sys
from datetime import datetime, timezone

from bson import ObjectId
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa
from auth import create_access_token, create_refresh_token  # noqa
from security import decrypt_json  # noqa
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
BK = "/tmp/iter42_backup.pkl"
ADM = "test_iter42_uiadmin@keneya.gn"
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
sec = db.users.find_one({"email": "secretariat@keneya.gn"})
did = db.doctors.find_one({"user_id": str(doc["_id"])})["id"]
cmd = sys.argv[1]

if cmd == "setup":
    if not os.path.exists(BK):
        pickle.dump({"sec_mfa": sec.get("mfa_enabled"), "start": datetime.now(timezone.utc).isoformat(),
                     "users": [u["_id"] for u in db.users.find({}, {"_id": 1})],
                     "appts": [a["id"] for a in db.appointments.find({}, {"id": 1})],
                     "inv": [i["id"] for i in db.invoices.find({}, {"id": 1})],
                     "journals": list(db.daily_cash_journals.find({"doctor_id": did})),
                     "icd": db.icd10.count_documents({})}, open(BK, "wb"))
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": True}})
    if not db.users.find_one({"email": ADM}):
        aid = ObjectId()
        db.users.insert_one({"_id": aid, "email": ADM, "name": "TEST Iter42 Admin", "role": "admin", "mfa_enabled": True, "token_version": 0})
        db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": ADM, "role": "SUPER_ADMIN", "is_active": True,
                                   "first_name": "TEST", "last_name": "Admin"})
    if db.icd10.count_documents({}) == 0:
        db.icd10.insert_many([{"code": "B50", "label": "TEST Paludisme à Plasmodium falciparum"}, {"code": "J20", "label": "TEST Bronchite aiguë"}])
    print("setup ok", did)
elif cmd == "tokens":
    out = {}
    emails = ["dr.diallo@keneya.gn", "secretariat@keneya.gn", "patient@keneya.gn", ADM] + sys.argv[2:]
    for e in emails:
        u = db.users.find_one({"email": e}) or db.users.find_one({"_id": ObjectId(e)})
        out[e] = [create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)),
                  create_refresh_token(str(u["_id"]), u.get("token_version", 0)), str(u["_id"])]
    print(json.dumps(out))
elif cmd == "code_for":
    r = db.walkin_codes.find_one({"patient_id": sys.argv[2], "used": False}, sort=[("created_at", -1)])
    print(decrypt_json(r["code_enc"])["code"] if r else "NONE")
elif cmd == "find":
    u = db.users.find_one({"name": {"$regex": sys.argv[2]}})
    print(str(u["_id"]) if u else "NONE", u.get("phone") if u else "")
else:
    b = pickle.load(open(BK, "rb"))
    new_users = [u["_id"] for u in db.users.find({"_id": {"$nin": b["users"]}}, {"_id": 1})]
    ids = [str(i) for i in new_users]
    for c in ("appointments", "walkin_codes", "record_access_log", "patient_records", "consultations", "prescriptions",
              "rx_share_links", "invoices", "notifications", "emergency_access"):
        db[c].delete_many({"patient_id": {"$in": ids}})
    db.notifications.delete_many({"user_id": {"$in": ids}})
    db.appointments.delete_many({"id": {"$nin": b["appts"]}, "created_at": {"$gte": b["start"]}})
    db.invoices.delete_many({"id": {"$nin": b["inv"]}})
    db.daily_cash_journals.delete_many({"doctor_id": did})
    if b["journals"]:
        db.daily_cash_journals.insert_many(b["journals"])
    if b["icd"] == 0:
        db.icd10.delete_many({}); db.drug_catalog_meta.delete_many({"_id": "icd10"})
    db.admin_users.delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"_id": {"$in": new_users}})
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": b["sec_mfa"]}} if b["sec_mfa"] is not None else {"$unset": {"mfa_enabled": ""}})
    os.remove(BK)
    print("teardown ok; removed users", len(new_users))
