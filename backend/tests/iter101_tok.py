# Iteration 101 : jetons frais (access+refresh) pour un id utilisateur TEST. `python tests/iter101_tok.py <id>...`
import json
import os
import sys

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
import auth  # noqa: E402

DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
out = {}
for uid in sys.argv[1:]:
    u = DB.users.find_one({"_id": ObjectId(uid)})
    v = u.get("token_version", 0)
    out[uid] = [auth.create_access_token(uid, u["email"], u["role"], v), auth.create_refresh_token(uid, v)]
print(json.dumps(out))
