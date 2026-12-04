"""Cookies de session (aperçu) pour les captures : admin, médecin démo, secrétaire de test."""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from auth import create_access_token, create_refresh_token, hash_password  # noqa: E402

TEST_SEC = "test_secretaire@example.com"


async def main():
    doc = await db.users.find_one({"email": "dr.diallo@keneya.gn"})
    if not await db.users.find_one({"email": TEST_SEC}):
        d = await db.doctors.find_one({"user_id": str(doc["_id"])})
        await db.users.insert_one({"email": TEST_SEC, "password_hash": hash_password("Secr3t@ire2026!"), "name": "Secrétaire Test", "role": "secretary",
                                   "clinic_id": d["clinic_id"], "team_owner_id": str(doc["_id"]), "account_status": "ACTIVE", "mfa_enabled": True,
                                   "token_version": 0, "created_at": datetime.now(timezone.utc).isoformat()})
    out = {}
    for role, email in (("admin", os.environ.get("SHOT_ADMIN_EMAIL", "souleymaned441@gmail.com")), ("doctor", "dr.diallo@keneya.gn"), ("secretary", TEST_SEC), ("patient", "patient-4a24bac30c20@sans-email.guidoc")):
        await db.users.update_one({"email": email}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
        u = await db.users.find_one({"email": email})
        v = u.get("token_version", 0)
        out[role] = {"access_token": create_access_token(str(u["_id"]), email, u["role"], v), "refresh_token": create_refresh_token(str(u["_id"]), v)}
    print(json.dumps(out))


asyncio.run(main())
