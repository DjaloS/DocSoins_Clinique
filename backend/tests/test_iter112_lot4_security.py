"""Lot 4 A1 : le médecin et la secrétaire du cabinet gardent leurs actions ; l'admin est refusé (403) sur les routes staff."""
import asyncio
import os
import sys
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
PWD = os.environ.get("SEED_USER_PASSWORD")
AISSATOU = "6afc652d5dcba12b580d19f4"
LOOP = asyncio.new_event_loop()
STATE = {}


def _login(email):
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": email, "password": PWD})
    if r.status_code != 200:
        pytest.skip(f"login {email} failed {r.status_code}")
    return s


@pytest.fixture(scope="module")
def doc():
    return _login("dr.diallo@keneya.gn")


@pytest.fixture(scope="module")
def sec():
    return _login("secretariat@keneya.gn")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    aid = STATE.get("appt")
    if aid:
        a = LOOP.run_until_complete(db.appointments.find_one({"id": aid}))
        if a and a.get("slot_id"):
            LOOP.run_until_complete(db.slots.update_one({"id": a["slot_id"]}, {"$set": {"is_booked": False}}))
        LOOP.run_until_complete(db.appointments.delete_one({"id": aid}))
        LOOP.run_until_complete(db.notifications.delete_many({"appointment_id": aid}))


# Doctor books a TEST appointment, PATCH status ARRIVED/CONFIRMED and remind on her own appointment
def test_doctor_book_status_remind(doc):
    me = doc.get(f"{BASE}/doctors/me").json() if doc.get(f"{BASE}/doctors/me").status_code == 200 else None
    did = (me or {}).get("id") or "9e520d19-cf4f-421d-95f5-cf8fcb12bbe4"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    slots = [s for s in doc.get(f"{BASE}/slots", params={"doctor_id": did}).json()["items"]
             if not s["is_booked"] and f"{s['date']}T{s['start_time']}" > now and s["date"] > now[:10]]
    assert slots, "no free future slot"
    r = doc.post(f"{BASE}/appointments/staff-book", json={"slot_id": slots[-1]["id"], "patient_id": AISSATOU, "reason": "TEST_iter112", "oral_consent": True})
    assert r.status_code == 200, r.text
    STATE["appt"] = aid = r.json()["id"]
    STATE["doctor_id"] = did
    assert r.json()["status"] == "CONFIRMED"
    r = doc.post(f"{BASE}/appointments/{aid}/remind")
    assert r.status_code in (200, 400, 409), r.text
    print("doctor remind", r.status_code, r.text)
    r = doc.patch(f"{BASE}/appointments/{aid}/status", json={"status": "ARRIVED"})
    assert r.status_code == 200 and r.json()["status"] == "ARRIVED", r.text
    r = doc.patch(f"{BASE}/appointments/{aid}/status", json={"status": "CONFIRMED"})
    assert r.status_code == 200, r.text


# Secretary of the same cabinet: list, remind, status, cancel
def test_secretary_actions(sec):
    aid = STATE.get("appt") or pytest.skip("no appt")
    r = sec.get(f"{BASE}/appointments/doctor")
    assert r.status_code == 200
    items = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
    assert any(a["id"] == aid for a in items), "secretary does not see cabinet appointment"
    r = sec.post(f"{BASE}/appointments/{aid}/remind")
    assert r.status_code in (200, 400, 409), r.text
    print("secretary remind", r.status_code, r.text)
    r = sec.patch(f"{BASE}/appointments/{aid}/status", json={"status": "ARRIVED"})
    assert r.status_code == 200, r.text
    r = sec.patch(f"{BASE}/appointments/{aid}/status", json={"status": "CONFIRMED"})
    assert r.status_code == 200, r.text


# Admin blocked on staff routes (in-process: no admin session created)
def test_admin_blocked_on_staff_cancel():
    aid = STATE.get("appt") or pytest.skip("no appt")
    from fastapi import HTTPException
    from routers.appointments import _staff_appt
    fake_admin = {"_id": "x", "role": "admin", "email": "admin@example.com"}
    with pytest.raises(HTTPException) as e:
        LOOP.run_until_complete(_staff_appt(aid, fake_admin))
    assert e.value.status_code == 403
    # update_status / remind / staff-book reject admin at role level
    import routers.appointments as m
    import inspect
    for fn in (m.update_status, m.remind, m.staff_book):
        src = inspect.getsource(fn)
        assert 'require_roles("doctor", "secretary")' in src, fn.__name__


# Secretary cancels (cleanup + verify) -> status CANCELLED persisted
def test_secretary_staff_cancel(sec):
    aid = STATE.get("appt") or pytest.skip("no appt")
    r = sec.post(f"{BASE}/appointments/{aid}/staff-cancel", json={"reason": "Autre", "detail": "TEST_iter112"})
    assert r.status_code == 200, r.text
    a = LOOP.run_until_complete(db.appointments.find_one({"id": aid}, {"_id": 0, "status": 1}))
    assert a["status"] == "CANCELLED"
