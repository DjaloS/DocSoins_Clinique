# Iteration 96 : prépare des comptes TEST_ pour les tests UI 2FA (jetons d'accès, défi MFA réel). `python tests/iter96_ui_prep.py [clean]`
import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timezone

import pyotp
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
import auth  # noqa: E402
from fastapi import Response  # noqa: E402

DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = "TEST_Pass123!xyz"
OUT = "/tmp/iter96_ui.json"


async def _ok(*a, **k):
    return None
auth.verify_turnstile = _ok


class Req:
    class client:
        host = "127.0.0.1"
    headers: dict = {}
    cookies: dict = {}


def mk(role, **extra):
    email = f"test_ui96_{role}_{uuid.uuid4().hex[:6]}@example.com"
    uid = str(DB.users.insert_one({"email": email, "name": f"TEST_UI {role}", "role": role, "is_test": True, "account_status": "ACTIVE",
                                   "password_hash": auth.hash_password(PWD), "token_version": 0, "birth_date": "1990-01-01", "phone": "+224620000111",
                                   "created_at": datetime.now(timezone.utc).isoformat(), **extra}).inserted_id)
    return uid, email


def tok(uid):
    u = DB.users.find_one({"_id": ObjectId(uid)})
    return auth.create_access_token(uid, u["email"], u["role"], u.get("token_version", 0))


if __name__ == "__main__":
    if sys.argv[1:] == ["clean"]:
        d = json.load(open(OUT))
        for k in ("p1", "p2", "adm"):
            DB.users.delete_one({"_id": ObjectId(d[k]["uid"])})
            DB.trusted_devices.delete_many({"user_id": d[k]["uid"]})
            DB.mfa_challenges.delete_many({"user_id": d[k]["uid"]})
        DB.admin_users.delete_many({"user_id": d["adm"]["uid"]})
        DB.team_invites.delete_many({"id": "TEST_inv"})
        print("cleaned")
        sys.exit()
    out = {}
    uid, email = mk("patient")
    out["p1"] = {"uid": uid, "email": email, "token": tok(uid)}
    sec = pyotp.random_base32()
    codes = ["abcde-12345", "fedcb-54321"]
    uid, email = mk("patient", mfa_enabled=True, mfa_secret=auth.encrypt_data(sec), mfa_backup_codes=[auth._backup_hash(c) for c in codes])
    loop = asyncio.new_event_loop()
    chs = [loop.run_until_complete(auth.login(auth.LoginIn(email=email, password=PWD, turnstile_token="x"), Req(), Response()))["mfa_token"] for _ in range(3)]
    out["p2"] = {"uid": uid, "email": email, "secret": sec, "codes": codes, "mfa_tokens": chs}
    asec = pyotp.random_base32()
    uid, email = mk("admin", mfa_enabled=True, mfa_secret=auth.encrypt_data(asec))
    DB.admin_users.insert_one({"user_id": uid, "is_active": True, "is_test": True, "role": "SUPER_ADMIN", "email": email})
    out["adm"] = {"uid": uid, "email": email, "token": tok(uid)}
    d = DB.users.find_one({"email": "test-medecin@docsoins.test"})
    s = DB.users.find_one({"email": "test-secretaire@docsoins.test"})
    DB.users.update_one({"_id": d["_id"]}, {"$set": {"mfa_enabled": False}, "$unset": {"mfa_nudge_until": "", "mfa_secret": ""}})
    DB.users.update_one({"_id": s["_id"]}, {"$set": {"mfa_enabled": False}})
    out["doc"] = {"uid": str(d["_id"]), "token": tok(str(d["_id"]))}
    out["sec"] = {"uid": str(s["_id"]), "token": tok(str(s["_id"]))}
    json.dump(out, open(OUT, "w"))
    print(json.dumps(out))
