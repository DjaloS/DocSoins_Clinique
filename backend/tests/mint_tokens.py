"""Mint access JWTs (doctor, patient, admin) into /tmp/tokens.json and refresh last_seen_at for pro accounts."""
import json
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from bson import ObjectId  # noqa: E402
from pymongo import MongoClient  # noqa: E402
from auth import create_access_token  # noqa: E402

db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
out = {}
users = {"doctor": db.users.find_one({"_id": ObjectId("6ae3841ea1e958ee509d77d2")}),
         "patient": db.users.find_one({"_id": ObjectId("6ac4fd4ce5d11ff0620d33e2")}),
         "admin": db.users.find_one({"role": "admin"})}
for k, u in users.items():
    if u['role'] != 'patient':
        db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    out[k] = create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))
    out[k + "_email"] = u['email']
json.dump(out, open('/tmp/tokens.json', 'w'))
print({k: v for k, v in out.items() if k.endswith('_email')})
