"""Vérification rapide du flux Secrétariat (aperçu) : invitation, acceptation, blocage médical, suspension à l'expiration."""
import asyncio
import sys

import httpx
from bson import ObjectId
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from auth import create_access_token  # noqa: E402

API = "http://localhost:8001/api"


async def tok(email):
    from datetime import datetime, timezone
    await db.users.update_one({"email": email}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat(), "last_activity_at": datetime.now(timezone.utc).isoformat()}})
    u = await db.users.find_one({"email": email})
    return {"access_token": create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0))}


async def main():
    doc = await tok("dr.diallo@keneya.gn")
    async with httpx.AsyncClient(base_url=API, timeout=30) as c:
        r = await c.get("/v1/secretariat/me", cookies=doc)
        print("me", r.status_code, {k: r.json().get(k) for k in ("active", "seats", "used", "reason")})
        r = await c.post("/v1/secretariat/invites", json={"name": "Test Secrétaire", "email": "test_sec_smoke@example.com"}, cookies=doc)
        print("invite", r.status_code, r.json().get("email_status"), r.json().get("detail"))
        inv = await db.team_invites.find_one({"email": "test_sec_smoke@example.com", "status": "PENDING"})
        import secrets, hashlib
        t = secrets.token_urlsafe(32)
        await db.team_invites.update_one({"_id": inv["_id"]}, {"$set": {"token_hash": hashlib.sha256(t.encode()).hexdigest()}})
        print("info", (await c.get(f"/v1/secretariat/invite/{t}")).json())
        r = await c.post(f"/v1/secretariat/invite/{t}/accept", json={"password": "Secr3t@ire2026!"})
        print("accept", r.status_code, r.json())
        await db.users.update_one({"email": "test_sec_smoke@example.com"}, {"$set": {"mfa_enabled": True}})
        sec = await tok("test_sec_smoke@example.com")
        print("sec clinics", (await c.get("/clinics/mine", cookies=sec)).status_code)
        pid = str((await db.users.find_one({"email": "patient@keneya.gn"}))["_id"])
        for p in (f"/prescriptions/patient/{pid}", f"/records/{pid}", f"/reports/patient/{pid}"):
            r = await c.get(p, cookies=sec)
            print("medical", p, r.status_code, r.json().get("detail"))
        r = await c.post("/v1/secretariat/invites", json={"name": "Trop", "email": "test_sec_smoke2@example.com"}, cookies=doc)
        print("seat-limit", r.status_code, r.json().get("detail"))
        owner = str((await db.users.find_one({"email": "dr.diallo@keneya.gn"}))["_id"])
        sub = await db.subscriptions.find_one({"user_id": owner})
        await db.subscriptions.update_one({"user_id": owner}, {"$set": {"expires_at": "2020-01-01T00:00:00+00:00"}})
        r = await c.get("/clinics/mine", cookies=sec)
        print("expired sec", r.status_code, r.json().get("detail"))
        r = await c.get("/v1/secretariat/me", cookies=doc)
        print("expired me", r.status_code)
        su = await db.users.find_one({"email": "test_sec_smoke@example.com"})
        print("suspended flag", bool(su.get("team_suspended_at")))
        await db.subscriptions.update_one({"user_id": owner}, {"$set": {"expires_at": sub["expires_at"], "status": sub["status"]}})
        print("restored sec", (await c.get("/clinics/mine", cookies=sec)).status_code)
        await db.secretariat_options.update_one({"owner_id": owner}, {"$set": {"enabled": False}})
        r = await c.post("/v1/secretariat/invites", json={"name": "Off", "email": "test_sec_smoke3@example.com"}, cookies=doc)
        print("option off invite", r.status_code, r.json().get("detail"))
        await db.secretariat_options.update_one({"owner_id": owner}, {"$set": {"enabled": True}})
        await c.get("/v1/secretariat/me", cookies=doc)
        await db.users.delete_one({"email": "test_sec_smoke@example.com"})
        await db.team_invites.delete_many({"email": {"$regex": "^test_sec_smoke"}})
        await db.team_log.delete_many({"owner_id": owner, "action": {"$regex": "test_sec_smoke|Test Secrétaire|Trop|rétabli|suspendu"}})
        await db.email_log.delete_many({"kind": "subscription", "to": {"$regex": "^dr"}, "at": {"$gt": "2026-11-06"}})


asyncio.run(main())
