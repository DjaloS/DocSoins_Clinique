# Iteration 55 helper: wait for the UI-requested care code of the TEST ui55 patient and set it to a known value (123456)
import os, sys, time
from dotenv import load_dotenv
from pymongo import MongoClient
sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from routers.care import _hash  # noqa: E402
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
pid = sys.argv[1]
for _ in range(240):
    r = db.care_codes.update_one({"patient_id": pid, "used": False, "patched": {"$exists": False}},
                                 {"$set": {"code_hash": _hash(pid, "123456"), "patched": True}})
    if r.modified_count:
        print("patched"); break
    time.sleep(0.5)
