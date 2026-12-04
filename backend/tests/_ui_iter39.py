"""Iter39 UI setup/teardown: python _ui_iter39.py setup|tokens|teardown"""
import os
import pickle
import sys
from bson import ObjectId
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa
from auth import create_access_token, create_refresh_token  # noqa
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
BK = "/tmp/iter39_backup.pkl"
ADM = "test_iter39_ui_admin@keneya.gn"
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
sec = db.users.find_one({"email": "secretariat@keneya.gn"})
pat = db.users.find_one({"email": "patient@keneya.gn"})

if sys.argv[1] == "setup":
    if not os.path.exists(BK):
        pickle.dump({"doc_mfa": doc.get("mfa_enabled"), "sec_mfa": sec.get("mfa_enabled"),
                     "rec": db.patient_records.find_one({"patient_id": str(pat["_id"])}),
                     "rx": [d["id"] for d in db.prescriptions.find({}, {"id": 1})],
                     "meta": db.drug_catalog_meta.find_one({"_id": "catalog"})}, open(BK, "wb"))
    db.users.update_many({"_id": {"$in": [doc["_id"], sec["_id"]]}}, {"$set": {"mfa_enabled": True}})
    if not db.users.find_one({"email": ADM}):
        aid = ObjectId()
        db.users.insert_one({"_id": aid, "email": ADM, "name": "TEST UI Admin", "role": "admin", "mfa_enabled": True, "token_version": 0})
        db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": ADM, "role": "ADMIN_STAFF", "is_active": True,
                                   "first_name": "TEST", "last_name": "Admin"})
    print("setup ok")
elif sys.argv[1] == "tokens":
    for u in (doc, sec, db.users.find_one({"email": ADM}), pat):
        print(u["email"], create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)),
              create_refresh_token(str(u["_id"]), u.get("token_version", 0)))
else:
    b = pickle.load(open(BK, "rb"))
    new_rx = [d["id"] for d in db.prescriptions.find({}, {"id": 1}) if d["id"] not in b["rx"]]
    db.prescriptions.delete_many({"id": {"$in": new_rx}})
    db.rx_share_links.delete_many({})
    db.rx_templates.delete_many({"doctor_id": str(doc["_id"])})
    db.rx_favorites.delete_many({"doctor_id": str(doc["_id"])})
    db.drug_catalog.delete_many({})
    if b["meta"]:
        db.drug_catalog_meta.replace_one({"_id": "catalog"}, b["meta"])
    if b["rec"]:
        db.patient_records.replace_one({"_id": b["rec"]["_id"]}, b["rec"])
    a = db.users.find_one({"email": ADM})
    if a:
        db.admin_users.delete_one({"user_id": str(a["_id"])})
        db.users.delete_one({"_id": a["_id"]})
    for u, v in ((doc, b["doc_mfa"]), (sec, b["sec_mfa"])):
        db.users.update_one({"_id": u["_id"]}, {"$set": {"mfa_enabled": v}} if v is not None else {"$unset": {"mfa_enabled": ""}})
    os.remove(BK)
    print("teardown ok; removed rx", len(new_rx))
