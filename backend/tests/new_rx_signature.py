"""Crée une nouvelle ordonnance signée (médecin démo → patient démo) et vérifie la signature dans le document."""
import asyncio
import sys
from datetime import datetime, timezone

import httpx
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from auth import create_access_token  # noqa: E402


async def main():
    await db.users.update_one({"email": "dr.diallo@keneya.gn"}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    u = await db.users.find_one({"email": "dr.diallo@keneya.gn"})
    p = await db.users.find_one({"email": "patient@keneya.gn"})
    ck = {"access_token": create_access_token(str(u["_id"]), u["email"], "doctor", u.get("token_version", 0))}
    body = {"patient_id": str(p["_id"]), "patient_name": p["name"], "items": [
        {"name": "Amoxicilline 1 g", "dci": "amoxicilline", "form": "comprimé", "unit": "comprimé", "route": "orale",
         "intakes": {"morning": 1, "noon": 1, "evening": 1}, "meal": "pendant", "duration_days": 7, "quantity": 21, "box_size": 14, "boxes": 2}]}
    async with httpx.AsyncClient(base_url="http://localhost:8001/api", timeout=30) as c:
        await db.doctors.update_one({"user_id": str(u["_id"])}, {"$set": {"onmg_number": ""}})
        r = await c.post("/prescriptions", json=body, cookies=ck)
        print("without onmg", r.status_code, r.json().get("detail"))
        await db.doctors.update_one({"user_id": str(u["_id"])}, {"$set": {"onmg_number": "DEMO-0001"}})
        r = await c.post("/prescriptions", json=body, cookies=ck)
        print("create", r.status_code, r.json().get("id"), r.json().get("detail"))
        d = (await c.get(f"/prescriptions/{r.json()['id']}/document", cookies=ck)).json()
        print("signature in document:", bool((d.get("doctor") or {}).get("signature")))


asyncio.run(main())
