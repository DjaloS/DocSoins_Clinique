"""Une secrétaire d'un autre cabinet ne peut modifier aucun rendez-vous : refus 403."""
import asyncio
import sys

import httpx

sys.path.insert(0, "/app/backend")
from database import db  # noqa: E402
from auth import create_access_token  # noqa: E402

API = "http://localhost:8001/api"
LOOP = asyncio.new_event_loop()


async def _setup():
    sec = await db.users.find_one({"email": "secretariat@keneya.gn"})
    mine = [d["id"] async for d in db.doctors.find({"clinic_id": sec["clinic_id"]}, {"id": 1})]
    a = await db.appointments.find_one({"doctor_id": {"$nin": mine}, "status": {"$in": ["CONFIRMED", "PENDING"]}}, {"_id": 0, "id": 1, "status": 1})
    if not a:
        other = await db.doctors.find_one({"id": {"$nin": mine}}, {"id": 1}) or {"id": "TEST_other_doctor"}
        a = {"id": "TEST_iso_appt", "status": "CONFIRMED"}
        await db.appointments.update_one({"id": a["id"]}, {"$set": {**a, "doctor_id": other["id"], "patient_id": "x", "date": "2099-01-01", "start_time": "09:00", "is_test": True}}, upsert=True)
    return a, create_access_token(str(sec["_id"]), sec["email"], "secretary", sec.get("token_version", 0))


def test_other_cabinet_secretary_gets_403():
    a, token = LOOP.run_until_complete(_setup())
    assert a, "aucun rendez-vous d'un autre cabinet"
    with httpx.Client(base_url=API, headers={"Authorization": f"Bearer {token}"}) as c:
        for m, url, body in [("patch", f"/appointments/{a['id']}/status", {"status": "CANCELLED"}),
                             ("patch", f"/appointments/{a['id']}/status", {"status": "ARRIVED"}),
                             ("post", f"/appointments/{a['id']}/staff-cancel", {"reason": "Médecin absent"}),
                             ("post", f"/appointments/{a['id']}/remind", None)]:
            res = c.request(m.upper(), url, json=body)
            assert res.status_code == 403, f"{url} -> {res.status_code} {res.text}"
    after = LOOP.run_until_complete(db.appointments.find_one({"id": a["id"]}, {"_id": 0, "status": 1}))
    assert after["status"] == a["status"]
    LOOP.run_until_complete(db.appointments.delete_one({"id": "TEST_iso_appt"}))
