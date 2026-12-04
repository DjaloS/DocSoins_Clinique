# Iteration 128 cleanup: delete only TEST_ data created in this run (by ids / ids referenced), dry-run unless "apply"
import os, re, sys, json
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = len(sys.argv) > 1 and sys.argv[1] == "apply"
SINCE = "2026-12-01T20:5"
users = list(db.users.find({"name": "TEST_Parcours Ita", "created_at": {"$gte": SINCE}}, {"_id": 1, "name": 1}))
uids = [str(u["_id"]) for u in users]
appts = [a["id"] for a in db.appointments.find({"patient_id": {"$in": uids}}, {"id": 1})]
visits = [v["id"] for v in db.clinic_visits.find({"patient_id": {"$in": uids}}, {"id": 1})]
nums = [v.get("tracking_number") for v in db.clinic_visits.find({"id": {"$in": visits}}) if v.get("tracking_number")]
print("users", uids, "appts", appts, "visits", visits, nums)
keys = uids + appts + visits + nums + ["TEST_it128", "TEST_Parcours", "DS-0094"]
rx = re.compile("|".join(map(re.escape, keys)), re.I)
before = json.load(open("/tmp/it128_before.json"))["counts"]
for c in [c for c in before if c not in ("users", "appointments", "clinic_visits", "slots", "clinic_catalog", "clinic_members", "clinic_tenants", "clinics")]:
    if c in ("notifications", "clinic_audit"):
        ids = [d["_id"] for d in db[c].find({"$or": [{"created_at": {"$gte": SINCE}}, {"at": {"$gte": SINCE}}]}) if rx.search(str(d))]
    else:
        ids = [d["_id"] for d in db[c].find({}) if rx.search(str(d))] if db[c].count_documents({}) != before[c] else []
    print(c, "now", db[c].count_documents({}), "before", before[c], "matched", len(ids))
    if APPLY and ids:
        db[c].delete_many({"_id": {"$in": ids}})
print("counters", list(db.counters.find({"_id": {"$regex": "261201|ds_code"}})))
if APPLY:
    print("visits", db.clinic_visits.delete_many({"id": {"$in": visits}}).deleted_count)
    print("appts", db.appointments.delete_many({"id": {"$in": appts}}).deleted_count)
    print("slots del", db.slots.delete_many({"id": {"$regex": "^TEST_it128_"}}).deleted_count)
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(u) for u in uids]}, "name": {"$regex": "^TEST_"}}).deleted_count)
    print("counter visit del", db.counters.delete_one({"_id": "clinic_visit:DEMO-ATLA-CLINIQUE:261201"}).deleted_count)
    print("counter ds", db.counters.update_one({"_id": "ds_code"}, {"$set": {"seq": 93}}).modified_count)
    ls = json.load(open("/tmp/it128_cab_lastseen.json"))["last_seen_at"]
    print("cab last_seen restored", db.users.update_one({"email": "test-medecin@docsoins.test"}, {"$set": {"last_seen_at": ls}}).modified_count)
