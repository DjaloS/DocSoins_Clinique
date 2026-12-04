# Cleanup of iteration-126 TEST_ data, strictly by the ids created during this run
import os, re
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PATS = ["6b0d7a7917d39e41dd39077b", "6b0d7b767c8fdf13bbc481d0"]
APPTS = ["a674e865-4615-4f61-945a-0b08b36556e3", "b70a8331-d309-46fa-b2d6-02a2f71cba3f"]
SLOTS = ["0761c83b-d1c1-438d-8f39-2c8784de3880", "44dc7eb0-8636-4f01-993d-6d75e0e7a8f8"]
VISITS = ["15f3fe68-7bd5-4939-9625-e5dad8c53d07", "7d97a10c-23fb-4be5-83f2-a81db20eef2e"]
rx = re.compile("|".join(map(re.escape, PATS + APPTS + VISITS + ["261130-010", "261130-011", "TEST_Flux", "TEST_Visites"])), re.I)
# Notifications / audit created by this run (matched on our ids/numbers, created after the run started)
for c in ("notifications", "clinic_audit"):
    ids = [d["_id"] for d in db[c].find({"created_at": {"$gte": "2026-11-30T13:29"}}) if rx.search(str(d))]
    ids += [d["_id"] for d in db[c].find({"at": {"$gte": "2026-11-30T13:29"}}) if rx.search(str(d))]
    print(c, db[c].delete_many({"_id": {"$in": ids}}).deleted_count)
print("vitals", db.clinic_vitals.delete_many({"visit_id": {"$in": VISITS}}).deleted_count)
print("visits", db.clinic_visits.delete_many({"id": {"$in": VISITS}}).deleted_count)
print("appts", db.appointments.delete_many({"id": {"$in": APPTS}}).deleted_count)
print("slots freed", db.slots.update_many({"id": {"$in": SLOTS}}, {"$set": {"is_booked": False}}).modified_count)
print("users", db.users.delete_many({"_id": {"$in": [ObjectId(p) for p in PATS]}, "name": {"$regex": "^TEST_"}}).deleted_count)
print("counter visit", db.counters.update_one({"_id": "clinic_visit:DEMO-ATLA-CLINIQUE:261130", "seq": 11}, {"$set": {"seq": 9}}).modified_count)
print("counter ds", db.counters.update_one({"_id": "ds_code", "seq": 95}, {"$set": {"seq": 93}}).modified_count)
