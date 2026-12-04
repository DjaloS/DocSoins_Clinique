# Iteration 97 : compte TEST_ avec 2FA active pour l'écran code (UI). `python tests/iter97_mfa_user.py setup|code|clean`
import json
import os
import sys
from datetime import datetime, timezone

import pyotp
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import hash_password  # noqa: E402
from security import encrypt_data  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL = "test_iter97_mfa@docsoins.test"
SECRET_F = "/tmp/iter97_mfa.json"

cmd = sys.argv[1]
if cmd == "setup":
    secret = pyotp.random_base32()
    db.users.update_one({"email": EMAIL}, {"$set": {"name": "TEST_Mfa Ui", "role": "patient", "is_test": True, "account_status": "ACTIVE",
                                                    "password_hash": hash_password("TEST_Pass123!xyz"), "token_version": 0, "birth_date": "1990-01-01",
                                                    "mfa_enabled": True, "mfa_secret": encrypt_data(secret), "mfa_backup_codes": [],
                                                    "created_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    json.dump({"secret": secret}, open(SECRET_F, "w"))
    print("ok")
elif cmd == "code":
    print(pyotp.TOTP(json.load(open(SECRET_F))["secret"]).now())
else:
    u = db.users.find_one({"email": EMAIL})
    if u:
        uid = str(u["_id"])
        for c in ("trusted_devices", "mfa_challenges", "notifications"):
            db[c].delete_many({"user_id": uid})
        db.users.delete_one({"_id": u["_id"]})
    print("cleaned")
