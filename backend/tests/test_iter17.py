"""iter17 — password policy + waitlist notifications."""
import io
import os
import time
import uuid
import asyncio
import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE}/api"
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "keneya_sante_guinee")

PATIENT = ("patient@keneya.gn", "Passer123!")
DOCTOR_ID = "0c485e68-b77c-40e5-8703-c0270393a379"  # Dr. Mariama Diallo (verified seed)
STRONG = "Test#2026a"


# -------------- helpers --------------
def _mongo():
    return AsyncIOMotorClient(MONGO_URL)[DB_NAME]


def login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return s


@pytest.fixture
def patient_session():
    return login(*PATIENT)


@pytest.fixture
def tracker():
    created = {"users": [], "slots": [], "appts": [], "waitlist": [], "clinics": [], "doctors": [], "files": []}
    yield created
    async def cleanup():
        db = _mongo()
        from bson import ObjectId
        if created["users"]:
            await db.users.delete_many({"_id": {"$in": [ObjectId(u) for u in created["users"]]}})
        if created["slots"]:
            await db.slots.delete_many({"id": {"$in": created["slots"]}})
        if created["appts"]:
            await db.appointments.delete_many({"id": {"$in": created["appts"]}})
        if created["waitlist"]:
            await db.waitlist.delete_many({"id": {"$in": created["waitlist"]}})
        if created["clinics"]:
            await db.clinics.delete_many({"id": {"$in": created["clinics"]}})
        if created["doctors"]:
            await db.doctors.delete_many({"id": {"$in": created["doctors"]}})
        if created["files"]:
            await db.files.delete_many({"id": {"$in": created["files"]}})
    asyncio.get_event_loop().run_until_complete(cleanup())


# -------------- password policy on /api/auth/register --------------
WEAK_PASSWORDS = ["abc12345", "Abcdefgh", "Abcdefg1", "abcdefg1!"]


@pytest.mark.parametrize("pw", WEAK_PASSWORDS)
def test_register_weak_password_rejected(pw):
    email = f"test_weak_{uuid.uuid4().hex[:8]}@example.org"
    r = requests.post(f"{API}/auth/register", json={
        "email": email, "password": pw, "name": "TEST Weak", "birth_date": "1990-01-01",
    })
    assert r.status_code == 400, (pw, r.status_code, r.text)
    assert "Mot de passe trop faible" in r.json().get("detail", "")


def test_register_strong_password_ok_and_bcrypt12(tracker):
    email = f"test_strong_{uuid.uuid4().hex[:8]}@example.org"
    r = requests.post(f"{API}/auth/register", json={
        "email": email, "password": STRONG, "name": "TEST Strong", "birth_date": "1990-01-01",
    })
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    tracker["users"].append(uid)

    async def check():
        from bson import ObjectId
        u = await _mongo().users.find_one({"_id": ObjectId(uid)})
        assert u["password_hash"].startswith("$2b$12$"), u["password_hash"][:10]
    asyncio.get_event_loop().run_until_complete(check())


# -------------- reset-password enforces policy --------------
def test_reset_password_weak_rejected():
    r = requests.post(f"{API}/auth/reset-password", json={"token": "doesnotmatter", "password": "abc12345"})
    assert r.status_code == 400
    assert "Mot de passe trop faible" in r.json().get("detail", "")


# -------------- existing patient still logs in --------------
def test_existing_patient_login_still_works():
    r = requests.post(f"{API}/auth/login", json={"email": PATIENT[0], "password": PATIENT[1]})
    assert r.status_code == 200


# -------------- /api/pro/register and v1 alias --------------
def _pro_payload():
    uid = uuid.uuid4().hex[:8]
    return {
        "first_name": "TEST", "last_name": f"PRO{uid.upper()}", "phone": "+22462000000",
        "email": f"test_pro_{uid}@example.org", "specialty": "Cardiologie",
        "onmg_number": f"TEST{uid}", "clinic_name": "TEST Clinic", "commune": "Kaloum", "address": "TEST address",
    }


def _pdf_file():
    return ("license.pdf", io.BytesIO(b"%PDF-1.4\n%EOF"), "application/pdf")


@pytest.mark.parametrize("pw", WEAK_PASSWORDS[:2])
def test_pro_register_weak_password(pw):
    payload = _pro_payload()
    files = {"license_file": _pdf_file()}
    r = requests.post(f"{API}/pro/register", data={**payload, "password": pw}, files=files)
    assert r.status_code == 400
    assert "Mot de passe trop faible" in r.json().get("detail", "")


def test_pro_register_strong_ok_and_bcrypt12(tracker):
    payload = _pro_payload()
    files = {"license_file": _pdf_file()}
    r = requests.post(f"{API}/pro/register", data={**payload, "password": STRONG}, files=files)
    assert r.status_code == 200, r.text
    data = r.json()
    uid = data["id"]
    tracker["users"].append(uid)
    async def check():
        from bson import ObjectId
        u = await _mongo().users.find_one({"_id": ObjectId(uid)})
        assert u["password_hash"].startswith("$2b$12$")
        doc = await _mongo().doctors.find_one({"user_id": uid}, {"_id": 0, "id": 1, "clinic_id": 1, "license_file_id": 1})
        if doc:
            tracker["doctors"].append(doc["id"])
            if doc.get("clinic_id"):
                tracker["clinics"].append(doc["clinic_id"])
            if doc.get("license_file_id"):
                tracker["files"].append(doc["license_file_id"])
    asyncio.get_event_loop().run_until_complete(check())


def test_v1_register_doctor_alias_weak_rejected():
    payload = _pro_payload()
    files = {"license_file": _pdf_file()}
    r = requests.post(f"{API}/v1/auth/register-doctor", data={**payload, "password": "abc12345"}, files=files)
    assert r.status_code == 400
    assert "Mot de passe trop faible" in r.json().get("detail", "")


def test_v1_register_doctor_alias_strong_ok(tracker):
    payload = _pro_payload()
    files = {"license_file": _pdf_file()}
    r = requests.post(f"{API}/v1/auth/register-doctor", data={**payload, "password": STRONG}, files=files)
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    tracker["users"].append(uid)
    async def grab():
        doc = await _mongo().doctors.find_one({"user_id": uid}, {"_id": 0, "id": 1, "clinic_id": 1, "license_file_id": 1})
        if doc:
            tracker["doctors"].append(doc["id"])
            tracker["clinics"].append(doc["clinic_id"])
            tracker["files"].append(doc["license_file_id"])
    asyncio.get_event_loop().run_until_complete(grab())


# -------------- waitlist API --------------
def test_waitlist_unknown_doctor_404(patient_session):
    r = patient_session.post(f"{API}/waitlist", json={"doctor_id": "nope-xxx", "preferred_dates": []})
    assert r.status_code == 404


def test_waitlist_join_mine_duplicate_leave(patient_session, tracker):
    # Clean any pre-existing entry for this patient on DOCTOR_ID
    r0 = patient_session.get(f"{API}/waitlist/mine")
    for e in r0.json().get("items", []):
        if e["doctor_id"] == DOCTOR_ID:
            patient_session.delete(f"{API}/waitlist/{e['id']}")

    r = patient_session.post(f"{API}/waitlist", json={"doctor_id": DOCTOR_ID, "preferred_dates": []})
    assert r.status_code == 200, r.text
    entry_id = r.json()["id"]
    tracker["waitlist"].append(entry_id)
    assert r.json()["active"] is True

    mine = patient_session.get(f"{API}/waitlist/mine").json()
    assert any(e["id"] == entry_id for e in mine["items"])

    dup = patient_session.post(f"{API}/waitlist", json={"doctor_id": DOCTOR_ID, "preferred_dates": []})
    assert dup.status_code == 400

    d = patient_session.delete(f"{API}/waitlist/{entry_id}")
    assert d.status_code == 200
    assert d.json()["active"] is False


# -------------- waitlist notification on cancel --------------
def test_waitlist_notified_on_cancel(patient_session, tracker):
    # Prepare: create a slot >48h in future for DOCTOR_ID, book it as patient, then cancel.
    import datetime as dt
    future_date = (dt.datetime.utcnow() + dt.timedelta(days=5)).strftime("%Y-%m-%d")

    db = _mongo()
    slot_id = str(uuid.uuid4())
    async def seed_slot():
        await db.slots.insert_one({
            "id": slot_id, "doctor_id": DOCTOR_ID,
            "date": future_date, "start_time": "10:00", "end_time": "10:30",
            "is_booked": False, "created_at": dt.datetime.utcnow().isoformat(),
        })
    asyncio.get_event_loop().run_until_complete(seed_slot())
    tracker["slots"].append(slot_id)

    # Join waitlist (toutes dates) BEFORE booking so when it's freed, patient will be notified.
    # Clean pre-existing
    for e in patient_session.get(f"{API}/waitlist/mine").json().get("items", []):
        if e["doctor_id"] == DOCTOR_ID:
            patient_session.delete(f"{API}/waitlist/{e['id']}")
    wr = patient_session.post(f"{API}/waitlist", json={"doctor_id": DOCTOR_ID, "preferred_dates": []})
    assert wr.status_code == 200
    tracker["waitlist"].append(wr.json()["id"])

    # Book the slot as patient
    br = patient_session.post(f"{API}/appointments/book", json={"slot_id": slot_id, "mode": "IN_PERSON", "reason": "TEST"})
    assert br.status_code == 200, br.text
    appt = br.json()
    tracker["appts"].append(appt["id"])

    # Note: booking closed the waitlist entry (close_entry). Re-join to be notified when slot freed.
    wr2 = patient_session.post(f"{API}/waitlist", json={"doctor_id": DOCTOR_ID, "preferred_dates": []})
    assert wr2.status_code == 200
    tracker["waitlist"].append(wr2.json()["id"])

    # Cancel appointment (>48h away, unpaid -> allowed)
    cr = patient_session.post(f"{API}/appointments/{appt['id']}/cancel")
    assert cr.status_code == 200, cr.text

    # Wait for background broadcast
    time.sleep(4)

    async def read_slot():
        return await _mongo().slots.find_one({"id": slot_id}, {"_id": 0, "waitlist_notified": 1, "is_booked": 1})
    s = asyncio.get_event_loop().run_until_complete(read_slot())
    assert s is not None
    assert s.get("is_booked") is False
    # Should have notified >=1 entry
    assert s.get("waitlist_notified", 0) >= 1, s


# -------------- preferred_dates filter skips non-matching --------------
def test_waitlist_preferred_dates_filter(patient_session, tracker):
    import datetime as dt
    future_date = (dt.datetime.utcnow() + dt.timedelta(days=6)).strftime("%Y-%m-%d")
    other_date = (dt.datetime.utcnow() + dt.timedelta(days=20)).strftime("%Y-%m-%d")
    db = _mongo()
    slot_id = str(uuid.uuid4())
    async def seed():
        await db.slots.insert_one({
            "id": slot_id, "doctor_id": DOCTOR_ID,
            "date": future_date, "start_time": "11:00", "end_time": "11:30",
            "is_booked": False, "created_at": dt.datetime.utcnow().isoformat(),
        })
    asyncio.get_event_loop().run_until_complete(seed())
    tracker["slots"].append(slot_id)

    # clean existing entries
    for e in patient_session.get(f"{API}/waitlist/mine").json().get("items", []):
        if e["doctor_id"] == DOCTOR_ID:
            patient_session.delete(f"{API}/waitlist/{e['id']}")

    # Join with preferred_dates set to OTHER date (doesn't include future_date)
    wr = patient_session.post(f"{API}/waitlist", json={"doctor_id": DOCTOR_ID, "preferred_dates": [other_date]})
    assert wr.status_code == 200
    tracker["waitlist"].append(wr.json()["id"])

    br = patient_session.post(f"{API}/appointments/book", json={"slot_id": slot_id, "mode": "IN_PERSON"})
    assert br.status_code == 200
    appt = br.json()
    tracker["appts"].append(appt["id"])

    # Re-register waitlist with mismatched date after book closed it
    wr2 = patient_session.post(f"{API}/waitlist", json={"doctor_id": DOCTOR_ID, "preferred_dates": [other_date]})
    assert wr2.status_code == 200
    tracker["waitlist"].append(wr2.json()["id"])

    cr = patient_session.post(f"{API}/appointments/{appt['id']}/cancel")
    assert cr.status_code == 200
    time.sleep(4)

    s = asyncio.get_event_loop().run_until_complete(
        _mongo().slots.find_one({"id": slot_id}, {"_id": 0, "waitlist_notified": 1})
    )
    # Should be 0 (entry was skipped — preferred_dates didn't include freed date)
    assert s.get("waitlist_notified", 0) == 0, s
