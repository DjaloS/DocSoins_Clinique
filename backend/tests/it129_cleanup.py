# Iteration 129 cleanup: delete only TEST_ data created in this run (by ids / ids referenced), dry-run unless "apply"
import os, re, sys, json
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = len(sys.argv) > 1 and sys.argv[1] == "apply"
SINCE = "2026-12-01T21:43"
users = list(db.users.find({"name": {"$in": ["TEST_Sansrdv Itanc", "TEST_Rdvjour Itanc"]}, "created_at": {"$gte": SINCE}}, {"_id": 1, "name": 1}))
uids = [str(u["_id"]) for u in users]
appts = [a["id"] for a in db.appointments.find({"patient_id": {"$in": uids}}, {"id": 1})]
visits = [v["id"] for v in db.clinic_visits.find({"patient_id": {"$in": uids}}, {"id": 1})]
nums = [v.get("tracking_number") for v in db.clinic_visits.find({"id": {"$in": visits}}) if v.get("tracking_number")]
print("users", uids, "appts", appts, "visits", visits, nums)
keys = uids + appts + visits + nums + ["TEST_it129", "TEST_Sansrdv", "TEST_Rdvjour", "DS-0094", "DS-0095"]
rx = re.compile("|".join(map(re.escape, keys)), re.I)
before = json.load(open("/tmp/it129_before.json"))["counts"]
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
    print("slots del", db.slots.delete_many({"id": {"$regex": "^TEST_it129_"}}).deleted_count)
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(u) for u in uids]}, "name": {"$regex": "^TEST_"}}).deleted_count)
    ds = db.counters.find_one({"_id": "ds_code"})
    if ds and ds.get("seq") == 95: print("counter ds", db.counters.update_one({"_id": "ds_code"}, {"$set": {"seq": 93}}).modified_count)
    else: print("ds_code not reset (seq changed by someone else)", ds)
# extra docs referencing our TEST_ ids (found by full scan)
from bson import ObjectId as _O
EXTRA = {"patient_lookups": "6b0f42ce78d4d18d3ded392e", "record_access_log": "6b0f430178d4d18d3ded3938", "admin_audit_logs": "6b0f42ce78d4d18d3ded392f"}
for c, i in EXTRA.items():
    print("extra", c, db[c].count_documents({"_id": _O(i)}))
    if APPLY: db[c].delete_one({"_id": _O(i)})
