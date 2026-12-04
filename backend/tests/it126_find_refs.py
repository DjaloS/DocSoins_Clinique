# Find every document referencing the iteration-126 TEST_ data (read-only)
import os, re
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
pats = [str(u["_id"]) for u in db.users.find({"name": {"$in": ["TEST_Flux Clinique", "TEST_Visites Deux"]}}, {"_id": 1})]
appts = [a["id"] for a in db.appointments.find({"patient_id": {"$in": pats}}, {"id": 1})]
visits = [v["id"] for v in db.clinic_visits.find({"patient_id": {"$in": pats}}, {"id": 1})]
print("pats", pats, "appts", appts, "visits", visits)
keys = pats + appts + visits + ["261130-010", "261130-011", "TEST_Flux", "TEST_Visites", "620991260", "620991261"]
rx = re.compile("|".join(re.escape(k) for k in keys), re.I)
for c in db.list_collection_names():
    n = 0
    for d in db[c].find({"$or": [{"created_at": {"$gte": "2026-11-30T13:29"}}, {"at": {"$gte": "2026-11-30T13:29"}}, {"ts": {"$gte": "2026-11-30T13:29"}}, {"date": "2026-11-30"}, {"patient_id": {"$in": pats}}]}).limit(2000):
        if rx.search(str(d)):
            n += 1
            if n <= 3:
                print(c, str(d)[:260])
    if n:
        print("==", c, n)
print("counter", db.counters.find_one({"_id": "clinic_visit:DEMO-ATLA-CLINIQUE:261130"}))
print("notifications since", db.notifications.count_documents({"created_at": {"$gte": "2026-11-30T13:29"}}), "total", db.notifications.count_documents({}))
