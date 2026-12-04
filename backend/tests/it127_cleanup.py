# Iteration 127 cleanup: delete only TEST_ data created in this run (by ids / ids referenced), dry-run unless "apply"
import os, re, sys, json
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = len(sys.argv) > 1 and sys.argv[1] == "apply"
users = list(db.users.find({"name": {"$regex": "^TEST_(Direct|Infirmier|PlusTard|SansRdv|Visites|Nouveau|Cabinet) Ita$"}, "created_at": {"$gte": "2026-11-30T15:2"}}, {"_id": 1, "name": 1}))
uids = [str(u["_id"]) for u in users]
appts = [a["id"] for a in db.appointments.find({"patient_id": {"$in": uids}}, {"id": 1})]
visits = [v["id"] for v in db.clinic_visits.find({"patient_id": {"$in": uids}}, {"id": 1})]
nums = [v.get("tracking_number") for v in db.clinic_visits.find({"id": {"$in": visits}}) if v.get("tracking_number")]
print("users", [u["name"] for u in users]); print("appts", appts); print("visits", visits, nums)
keys = uids + appts + visits + nums + ["TEST_it127", "TEST_Direct", "TEST_Infirmier", "TEST_PlusTard", "TEST_SansRdv", "TEST_Visites", "TEST_Nouveau", "TEST_Cabinet", "TEST_ Pansement"]
rx = re.compile("|".join(map(re.escape, keys)), re.I)
before = json.load(open("/tmp/it127_before.json"))["counts"]
for c in [c for c in before if c not in ("users", "appointments", "clinic_visits", "slots", "clinic_catalog", "clinic_members", "clinic_tenants", "clinics")] + ["clinic_audit"]:
    ids = [d["_id"] for d in db[c].find({}) if rx.search(str(d))] if db[c].count_documents({}) != before[c] or c in ("notifications", "clinic_audit") else []
    if c in ("notifications", "clinic_audit"):
        ids = [d["_id"] for d in db[c].find({"$or": [{"created_at": {"$gte": "2026-11-30T15:2"}}, {"at": {"$gte": "2026-11-30T15:2"}}]}) if rx.search(str(d))]
    print(c, "now", db[c].count_documents({}), "before", before[c], "matched", len(ids))
    if APPLY and ids:
        db[c].delete_many({"_id": {"$in": ids}})
if APPLY:
    print("visits", db.clinic_visits.delete_many({"id": {"$in": visits}}).deleted_count)
    print("appts", db.appointments.delete_many({"id": {"$in": appts}}).deleted_count)
    print("slots del", db.slots.delete_many({"id": {"$regex": "^TEST_it127_"}}).deleted_count)
    print("slot freed", db.slots.update_one({"id": "6603eefc-a6be-4488-910b-8dbafede4cdd"}, {"$set": {"is_booked": False}}).modified_count)
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(u) for u in uids]}, "name": {"$regex": "^TEST_"}}).deleted_count)
    print("counter visit", db.counters.update_one({"_id": "clinic_visit:DEMO-ATLA-CLINIQUE:261130"}, {"$set": {"seq": 11}}).modified_count)
    print("counter ds", db.counters.update_one({"_id": "ds_code"}, {"$set": {"seq": 93}}).modified_count)
