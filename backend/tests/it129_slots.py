# Iteration 129: add (or remove with "del") TEST_it129_ slots for barry today (no free future slot today)
import os, sys, copy
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DOC = "8dedf8ac-b277-4260-8f3b-7315612070c1"
if len(sys.argv) > 1 and sys.argv[1] == "del":
    print("deleted", db.slots.delete_many({"id": {"$regex": "^TEST_it129_"}}).deleted_count); sys.exit()
base = db.slots.find_one({"doctor_id": DOC, "date": "2026-12-01"}, {"_id": 0})
print("base", base)
for t, e in [("22:00", "22:30"), ("22:30", "23:00")]:
    s = copy.deepcopy(base); s.update({"id": f"TEST_it129_{t.replace(':','')}", "start_time": t, "end_time": e, "is_booked": False})
    db.slots.insert_one(s)
print(list(db.slots.find({"id": {"$regex": "^TEST_it129_"}}, {"_id": 0, "id": 1, "start_time": 1})))
