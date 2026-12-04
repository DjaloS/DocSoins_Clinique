"""Mint JWT cookies for UI tests (iter44) and refresh last_seen_at for pro accounts."""
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from pymongo import MongoClient  # noqa: E402
from auth import create_access_token  # noqa: E402

db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
for e in sys.argv[1:]:
    u = db.users.find_one({"email": e})
    if u['role'] != 'patient':
        db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    print(e, str(u['_id']), create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0)))
