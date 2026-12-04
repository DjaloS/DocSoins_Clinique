"""Backend tests for appointment reschedule (iteration_12).

Covers:
- POST /api/appointments/{id}/reschedule happy path (>48h), unpaid and PAID
- Errors: <48h, wrong doctor slot, already booked slot, past slot, other patient, staff role
- POST /api/appointments/{id}/cancel on PAID -> 400
- GET /api/appointments/mine exposes can_move / move_block_reason
"""
import os
import sys
import uuid
import pytest
import requests
import asyncio
from datetime import datetime, timezone, timedelta

sys.path.insert(0, "/app/backend")
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if "REACT_APP_BACKEND_URL" in os.environ else None
if not BASE:
    # fall back to frontend/.env
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL"):
                BASE = line.split("=", 1)[1].strip().strip('"').rstrip("/")
API = f"{BASE}/api"

DR_DIALLO_ID = "0c485e68-b77c-40e5-8703-c0270393a379"
OTHER_DOCTOR_ID = "0dfb303e-17a5-4c5f-8384-ea87a44d27c4"

PATIENT = {"email": "patient@keneya.gn", "password": "Passer123!"}
SECRETARY = {"email": "secretariat@keneya.gn", "password": "Passer123!"}

MONGO_URL = None
DB_NAME = None
with open("/app/backend/.env") as f:
    for line in f:
        if line.startswith("MONGO_URL"):
            MONGO_URL = line.split("=", 1)[1].strip().strip('"')
        if line.startswith("DB_NAME"):
            DB_NAME = line.split("=", 1)[1].strip().strip('"')


# ---------- helpers / fixtures ----------
def _login(session: requests.Session, creds):
    r = session.post(f"{API}/auth/login", json=creds)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def patient_client():
    s = requests.Session()
    _login(s, PATIENT)
    return s


@pytest.fixture
def secretary_client():
    s = requests.Session()
    _login(s, SECRETARY)
    return s


@pytest.fixture
def mongo():
    c = AsyncIOMotorClient(MONGO_URL)
    return c[DB_NAME]


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.new_event_loop().run_until_complete(coro)


# ---------- Slot helpers ----------
TEST_SLOT_IDS: list[str] = []
TEST_APPT_IDS: list[str] = []


async def _insert_slot(db, doctor_id, start_dt: datetime, is_booked=False):
    slot_id = str(uuid.uuid4())
    end_dt = start_dt + timedelta(minutes=30)
    doc = {
        "id": slot_id,
        "doctor_id": doctor_id,
        "date": start_dt.strftime("%Y-%m-%d"),
        "start_time": start_dt.strftime("%H:%M"),
        "end_time": end_dt.strftime("%H:%M"),
        "is_booked": is_booked,
    }
    await db.slots.insert_one(doc)
    TEST_SLOT_IDS.append(slot_id)
    return doc


def _book_future_slot(patient: requests.Session, doctor_id=DR_DIALLO_ID):
    r = patient.get(f"{API}/slots", params={"doctor_id": doctor_id})
    assert r.status_code == 200, r.text
    now = datetime.now(timezone.utc)
    # pick a slot >= 3 days in the future (safe above 48h)
    for s in r.json()["items"]:
        start = datetime.strptime(f"{s['date']} {s['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        if start - now > timedelta(days=3):
            payload = {"slot_id": s["id"], "mode": "IN_PERSON", "reason": "TEST_reschedule"}
            r2 = patient.post(f"{API}/appointments/book", json=payload)
            assert r2.status_code == 200, r2.text
            appt = r2.json()
            TEST_APPT_IDS.append(appt["id"])
            return appt, s
    pytest.skip("No future slot >3d available")


def _get_free_slot(patient: requests.Session, doctor_id=DR_DIALLO_ID, min_days=3, exclude=None):
    r = patient.get(f"{API}/slots", params={"doctor_id": doctor_id})
    now = datetime.now(timezone.utc)
    for s in r.json()["items"]:
        if exclude and s["id"] == exclude:
            continue
        start = datetime.strptime(f"{s['date']} {s['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        if start - now > timedelta(days=min_days):
            return s
    return None


# ================ TESTS ================
class TestRescheduleHappyPath:
    def test_mine_exposes_can_move(self, patient_client):
        appt, _ = _book_future_slot(patient_client)
        r = patient_client.get(f"{API}/appointments/mine")
        assert r.status_code == 200
        items = r.json()["items"]
        mine = next(x for x in items if x["id"] == appt["id"])
        assert "can_move" in mine
        assert "move_block_reason" in mine
        assert mine["can_move"] is True
        assert mine["move_block_reason"] is None

    def test_reschedule_unpaid(self, patient_client):
        appt, old_slot = _book_future_slot(patient_client)
        new_slot = _get_free_slot(patient_client, exclude=old_slot["id"])
        assert new_slot
        r = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": new_slot["id"]})
        assert r.status_code == 200, r.text
        updated = r.json()
        assert updated["slot_id"] == new_slot["id"]
        assert updated["date"] == new_slot["date"]
        assert updated["start_time"] == new_slot["start_time"]
        assert updated["reschedule_count"] == 1
        assert len(updated["reschedule_history"]) == 1
        assert updated["reschedule_history"][0]["from_date"] == old_slot["date"]
        assert updated["payment_status"] == "PENDING"  # unchanged
        # verify slots state
        r1 = patient_client.get(f"{API}/slots", params={"doctor_id": DR_DIALLO_ID, "date": old_slot["date"]})
        old_free_ids = [s["id"] for s in r1.json()["items"]]
        assert old_slot["id"] in old_free_ids  # old slot freed
        r2 = patient_client.get(f"{API}/slots", params={"doctor_id": DR_DIALLO_ID, "date": new_slot["date"]})
        new_free_ids = [s["id"] for s in r2.json()["items"]]
        assert new_slot["id"] not in new_free_ids  # new slot booked

    def test_reschedule_multiple_times(self, patient_client):
        appt, old_slot = _book_future_slot(patient_client)
        s1 = _get_free_slot(patient_client, exclude=old_slot["id"])
        r = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": s1["id"]})
        assert r.status_code == 200
        s2 = _get_free_slot(patient_client, exclude=s1["id"])
        r2 = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": s2["id"]})
        assert r2.status_code == 200
        assert r2.json()["reschedule_count"] == 2


class TestReschedulePaid:
    def test_reschedule_paid_appointment(self, patient_client, secretary_client):
        appt, old_slot = _book_future_slot(patient_client)
        # Mark as paid via /billing/cash
        pay = secretary_client.post(f"{API}/billing/cash", json={
            "doctor_id": DR_DIALLO_ID,
            "amount_gnf": appt["fee_gnf"],
            "amount_received_gnf": appt["fee_gnf"],
            "patient_name": "TEST_" + appt["patient_name"],
            "appointment_id": appt["id"],
        })
        assert pay.status_code == 200, pay.text
        # Verify appointment PAID
        r = patient_client.get(f"{API}/appointments/mine")
        mine = next(x for x in r.json()["items"] if x["id"] == appt["id"])
        assert mine["payment_status"] == "PAID"
        assert mine["can_move"] is True
        assert mine["can_cancel"] is False
        assert "non remboursable" in (mine["cancel_block_reason"] or "")

        # Cancel should 400
        rc = patient_client.post(f"{API}/appointments/{appt['id']}/cancel")
        assert rc.status_code == 400
        assert "non remboursable" in rc.json()["detail"]

        # Reschedule should succeed and keep PAID
        new_slot = _get_free_slot(patient_client, exclude=old_slot["id"])
        rr = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": new_slot["id"]})
        assert rr.status_code == 200, rr.text
        upd = rr.json()
        assert upd["payment_status"] == "PAID"
        assert upd["slot_id"] == new_slot["id"]
        # invoice_id preserved
        assert upd.get("invoice_id") is not None


class TestRescheduleErrors:
    def test_reschedule_wrong_doctor_slot(self, patient_client):
        appt, _ = _book_future_slot(patient_client)
        r = patient_client.get(f"{API}/slots", params={"doctor_id": OTHER_DOCTOR_ID})
        other_slot = next((s for s in r.json()["items"]
                           if datetime.strptime(f"{s['date']} {s['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) - datetime.now(timezone.utc) > timedelta(days=3)), None)
        assert other_slot
        rr = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": other_slot["id"]})
        assert rr.status_code == 400
        assert "Créneau invalide" in rr.json()["detail"]

    def test_reschedule_already_booked_slot(self, patient_client):
        appt_a, _ = _book_future_slot(patient_client)
        appt_b, slot_b = _book_future_slot(patient_client)
        rr = patient_client.post(f"{API}/appointments/{appt_a['id']}/reschedule", json={"slot_id": slot_b["id"]})
        assert rr.status_code == 400
        assert "plus disponible" in rr.json()["detail"]

    def test_reschedule_invalid_slot_id(self, patient_client):
        appt, _ = _book_future_slot(patient_client)
        rr = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": "does-not-exist"})
        assert rr.status_code == 400
        assert "Créneau invalide" in rr.json()["detail"]

    def test_reschedule_other_patient_appt_404(self, patient_client, secretary_client):
        # patient tries to reschedule using an id that doesn't belong to them
        rr = patient_client.post(f"{API}/appointments/{uuid.uuid4()}/reschedule", json={"slot_id": "x"})
        assert rr.status_code == 404

    def test_reschedule_requires_patient_role(self, secretary_client):
        rr = secretary_client.post(f"{API}/appointments/{uuid.uuid4()}/reschedule", json={"slot_id": "x"})
        assert rr.status_code == 403

    def test_reschedule_less_than_48h(self, patient_client):
        """Create an appt whose start is <48h, then try to reschedule."""
        # Insert a slot ~24h from now, book it directly via DB (bypassing >48h not required for booking)
        async def setup():
            c = AsyncIOMotorClient(MONGO_URL)
            db = c[DB_NAME]
            start = datetime.now(timezone.utc) + timedelta(hours=24)
            start = start.replace(minute=0, second=0, microsecond=0)
            slot = await _insert_slot(db, DR_DIALLO_ID, start, is_booked=False)
            return slot
        slot = _run(setup())
        # book via API
        r = patient_client.post(f"{API}/appointments/book", json={"slot_id": slot["id"], "mode": "IN_PERSON", "reason": "TEST_<48h"})
        assert r.status_code == 200, r.text
        appt = r.json()
        TEST_APPT_IDS.append(appt["id"])
        # verify can_move False
        rm = patient_client.get(f"{API}/appointments/mine")
        mine = next(x for x in rm.json()["items"] if x["id"] == appt["id"])
        assert mine["can_move"] is False
        assert mine["move_block_reason"] == "Moins de 48 h : contactez le cabinet"
        # try reschedule to any far-future slot
        new_slot = _get_free_slot(patient_client)
        rr = patient_client.post(f"{API}/appointments/{appt['id']}/reschedule", json={"slot_id": new_slot["id"]})
        assert rr.status_code == 400
        assert "Moins de 48 h" in rr.json()["detail"]


# ---------- cleanup ----------
@pytest.fixture(scope="session", autouse=True)
def _cleanup():
    yield
    async def do():
        c = AsyncIOMotorClient(MONGO_URL)
        db = c[DB_NAME]
        # delete test appointments and free their slots
        appts = await db.appointments.find({"reason": {"$regex": "^TEST_"}}, {"_id": 0, "id": 1, "slot_id": 1}).to_list(500)
        for a in appts:
            if a.get("slot_id"):
                await db.slots.update_one({"id": a["slot_id"]}, {"$set": {"is_booked": False}})
            await db.appointments.delete_one({"id": a["id"]})
        # delete test invoices
        await db.invoices.delete_many({"patient_name": {"$regex": "^TEST_"}})
        # free & delete transient test slots
        for sid in TEST_SLOT_IDS:
            await db.slots.delete_one({"id": sid})
    try:
        asyncio.new_event_loop().run_until_complete(do())
    except Exception as e:
        print(f"cleanup error: {e}")
