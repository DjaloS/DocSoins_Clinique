# Iteration 102 : pose email_add.hash = sha256('123456') dès que le code est demandé (test UI). `python tests/iter102_code_watch.py <id>`
import hashlib
import os
import sys
import time

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
H = hashlib.sha256(b"123456").hexdigest()
end = time.time() + 240
while time.time() < end:
    r = DB.users.update_one({"_id": ObjectId(sys.argv[1]), "email_add": {"$exists": True}, "email_add.hash": {"$ne": H}}, {"$set": {"email_add.hash": H}})
    if r.modified_count:
        print("hash set", flush=True)
    time.sleep(0.5)
