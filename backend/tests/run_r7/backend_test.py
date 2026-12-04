"""Iteration 11 backend tests — Mes rendez-vous (cancel 48h) + signature médecin + snapshot."""
import os
import asyncio
from datetime import datetime, timezone, timedelta

import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE}/api"

ADMIN = ("souleymaned441@gmail.com", "Keneya2026!")
DOCTOR = ("dr.diallo@keneya.gn", "Passer123!")
SECRET = ("secretariat@keneya.gn", "Passer123!")
PATIENT = ("patient@keneya.gn", "Passer123!")

DIALLO_DOCTOR_ID = "0c485e68-b77c-40e5-8703-c0270393a379"

# Tiny 1x1 PNG data URL
PNG_1x1 = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
PNG_V2 = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEUlEQVR4nGP8z8AARIyMEAoAE4YBHWwRpUEAAAAASUVORK5CYII="
)


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login {email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin(): return _login(*ADMIN)
@pytest.fixture(scope="module")
def doctor(): return _login(*DOCTOR)
@pytest.fixture(scope="module")
def secretary(): return _login(*SECRET)
@pytest.fixture(scope="module")
def patient(): return _login(*PATIENT)


# ---------- helpers for direct DB tweaks (simulate <48h / PAID) ----------
def _db():
    cli = AsyncIOMotorClient(os.environ["MONGO_URL"])
    return cli[os.environ["DB_NAME"]]


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


def _get_free_slot(session, after_days):
    """Return the first free slot for Diallo with date >= today+after_days."""
    r = session.get(f"{API}/slots", params={"doctor_id": DIALLO_DOCTOR_ID})
    assert r.status_code == 200
    today = datetime.now(timezone.utc).date()
    for s in r.json()["items"]:
        d = datetime.strptime(s["date"], "%Y-%m-%d").date()
        if (d - today).days >= after_days:
            return s
    pytest.skip(f"No free slot with offset >= {after_days} days")


def _book(session, slot_id, reason="TEST_"):
    return session.post(f"{API}/appointments/book", json={"slot_id": slot_id, "mode": "IN_PERSON", "reason": reason})


# =============== Signature endpoints ===============
def test_signature_role_patient_forbidden(patient):
    r = patient.get(f"{API}/doctors/me/signature")
    assert r.status_code == 403
    r = patient.put(f"{API}/doctors/me/signature", json={"data_url": PNG_1x1})
    assert r.status_code == 403


def test_signature_role_secretary_forbidden(secretary):
    r = secretary.get(f"{API}/doctors/me/signature")
    assert r.status_code == 403


def test_signature_doctor_put_and_get(doctor):
    r = doctor.put(f"{API}/doctors/me/signature", json={"data_url": PNG_1x1})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["data_url"] == PNG_1x1
    assert j.get("updated_at")

    r = doctor.get(f"{API}/doctors/me/signature")
    assert r.status_code == 200
    assert r.json()["data_url"] == PNG_1x1


def test_signature_invalid_format(doctor):
    r = doctor.put(f"{API}/doctors/me/signature", json={"data_url": "data:image/jpeg;base64,AAAA"})
    assert r.status_code == 400
    r = doctor.put(f"{API}/doctors/me/signature", json={"data_url": "not-a-data-url"})
    assert r.status_code == 400


def test_signature_not_leaked_public_endpoints(doctor, admin):
    # Public list
    r = requests.get(f"{API}/doctors")
    assert r.status_code == 200
    for d in r.json()["items"]:
        assert "signature_png" not in d, f"signature_png leaked in /doctors for {d['id']}"
    # Public detail
    r = requests.get(f"{API}/doctors/{DIALLO_DOCTOR_ID}")
    assert r.status_code == 200
    assert "signature_png" not in r.json()
    # Admin doctors
    r = admin.get(f"{API}/admin/doctors")
    assert r.status_code == 200
    for d in r.json().get("items", []):
        assert "signature_png" not in d, f"signature_png leaked in /admin/doctors for {d['id']}"


# =============== my_appointments enrichment + cancel ===============
def test_mine_enriched_fields(patient):
    # Book one upcoming slot >=3 days ahead
    slot = _get_free_slot(patient, after_days=3)
    r = _book(patient, slot["id"], reason="TEST_mine_enrich")
    assert r.status_code == 200, r.text
    appt_id = r.json()["id"]

    r = patient.get(f"{API}/appointments/mine")
    assert r.status_code == 200
    data = r.json()
    assert data.get("cancel_min_hours") == 48
    item = next((a for a in data["items"] if a["id"] == appt_id), None)
    assert item is not None
    for k in ("specialty", "clinic_name", "clinic_address", "clinic_phone",
              "is_upcoming", "can_cancel", "cancel_block_reason"):
        assert k in item, f"missing {k}"
    assert item["is_upcoming"] is True
    assert item["can_cancel"] is True
    assert item["cancel_block_reason"] is None

    # Cleanup: cancel this appointment
    r = patient.post(f"{API}/appointments/{appt_id}/cancel")
    assert r.status_code == 200


def test_cancel_more_than_48h_frees_slot(patient):
    slot = _get_free_slot(patient, after_days=3)
    r = _book(patient, slot["id"], reason="TEST_cancel_ok")
    assert r.status_code == 200
    appt_id = r.json()["id"]

    r = patient.post(f"{API}/appointments/{appt_id}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"

    # Verify slot is free again and visible
    r = patient.get(f"{API}/slots", params={"doctor_id": DIALLO_DOCTOR_ID, "date": slot["date"]})
    assert r.status_code == 200
    ids = [s["id"] for s in r.json()["items"]]
    assert slot["id"] in ids, "slot not freed in GET /api/slots"

    # Status moved to past (CANCELLED => is_upcoming False)
    r = patient.get(f"{API}/appointments/mine")
    item = next(a for a in r.json()["items"] if a["id"] == appt_id)
    assert item["status"] == "CANCELLED"
    assert item["is_upcoming"] is False


def test_cancel_less_than_48h_blocked(patient):
    # Book a slot >=3 days ahead then set date to tomorrow in DB to force <48h
    slot = _get_free_slot(patient, after_days=3)
    r = _book(patient, slot["id"], reason="TEST_lt48")
    assert r.status_code == 200
    appt_id = r.json()["id"]

    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).strftime("%Y-%m-%d")

    async def _tweak():
        db = _db()
        await db.appointments.update_one({"id": appt_id}, {"$set": {"date": tomorrow, "start_time": "09:00"}})
    asyncio.run(_tweak())

    r = patient.post(f"{API}/appointments/{appt_id}/cancel")
    assert r.status_code == 400
    assert "Moins de 48" in r.json()["detail"]

    # In /mine, can_cancel should be False, cancel_block_reason should mention 48
    r = patient.get(f"{API}/appointments/mine")
    item = next(a for a in r.json()["items"] if a["id"] == appt_id)
    assert item["can_cancel"] is False
    assert item["cancel_block_reason"] and "48" in item["cancel_block_reason"]
    assert item["clinic_phone"]  # phone exposed for cabinet

    # Cleanup
    async def _rm():
        db = _db()
        await db.appointments.delete_one({"id": appt_id})
        await db.slots.update_one({"id": slot["id"]}, {"$set": {"is_booked": False}})
    asyncio.run(_rm())


def test_cancel_paid_blocked(patient):
    slot = _get_free_slot(patient, after_days=3)
    r = _book(patient, slot["id"], reason="TEST_paid")
    assert r.status_code == 200
    appt_id = r.json()["id"]

    async def _pay():
        db = _db()
        await db.appointments.update_one({"id": appt_id}, {"$set": {"payment_status": "PAID"}})
    asyncio.run(_pay())

    r = patient.post(f"{API}/appointments/{appt_id}/cancel")
    assert r.status_code == 400
    assert "payé" in r.json()["detail"].lower() or "paye" in r.json()["detail"].lower()

    r = patient.get(f"{API}/appointments/mine")
    item = next(a for a in r.json()["items"] if a["id"] == appt_id)
    assert item["can_cancel"] is False
    assert "remboursement" in item["cancel_block_reason"].lower()

    # Cleanup
    async def _rm():
        db = _db()
        await db.appointments.delete_one({"id": appt_id})
        await db.slots.update_one({"id": slot["id"]}, {"$set": {"is_booked": False}})
    asyncio.run(_rm())


def test_cancel_other_patient_appt_404(patient, doctor):
    # Create an appointment for someone else via DB directly isn't easy;
    # instead use another appt we know doesn't belong — fake id.
    r = patient.post(f"{API}/appointments/does-not-exist-xyz/cancel")
    assert r.status_code == 404


def test_cancel_staff_forbidden(doctor, secretary, admin):
    for s, role in [(doctor, "doctor"), (secretary, "secretary"), (admin, "admin")]:
        r = s.post(f"{API}/appointments/any-id/cancel")
        assert r.status_code == 403, f"{role} should be 403, got {r.status_code}"


# =============== Signature snapshot in prescriptions ===============
def _create_rx(doctor_session):
    # Get real patient _id
    me = _login(*PATIENT)
    r = me.get(f"{API}/auth/me")
    assert r.status_code == 200
    pid = r.json()["id"]
    pname = r.json()["name"]
    r = doctor_session.post(f"{API}/prescriptions", json={
        "patient_id": pid, "patient_name": pname,
        "items": [{"name": "Paracétamol 500mg", "dosage": "1cp", "duration": "3j", "instructions": "matin"}],
        "notes": "TEST_signature_snapshot",
    })
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_prescription_snapshots_signature(doctor, patient):
    # Ensure signature saved (PNG_1x1)
    r = doctor.put(f"{API}/doctors/me/signature", json={"data_url": PNG_1x1})
    assert r.status_code == 200

    rx_id = _create_rx(doctor)
    r = patient.get(f"{API}/prescriptions/{rx_id}/document")
    assert r.status_code == 200
    doc = r.json()
    assert doc["doctor"]["signature"] == PNG_1x1

    # Replace signature with PNG_V2 -> old rx keeps PNG_1x1
    r = doctor.put(f"{API}/doctors/me/signature", json={"data_url": PNG_V2})
    assert r.status_code == 200

    r = patient.get(f"{API}/prescriptions/{rx_id}/document")
    assert r.status_code == 200
    assert r.json()["doctor"]["signature"] == PNG_1x1, "old prescription should keep original signature"

    # Cleanup rx
    async def _rm():
        db = _db()
        await db.prescriptions.delete_one({"id": rx_id})
    asyncio.run(_rm())


def test_prescription_no_signature_returns_null(doctor, patient):
    """A prescription whose snapshot has no signature (pre-signature era) must return null."""
    rx_id = _create_rx(doctor)

    # Simulate pre-signature prescription: strip signature from snapshot
    async def _strip():
        db = _db()
        await db.prescriptions.update_one({"id": rx_id}, {"$set": {"doctor_snapshot.signature": None}})
    asyncio.run(_strip())

    r = patient.get(f"{API}/prescriptions/{rx_id}/document")
    assert r.status_code == 200
    assert r.json()["doctor"]["signature"] is None

    # Cleanup
    async def _rm():
        db = _db()
        await db.prescriptions.delete_one({"id": rx_id})
    asyncio.run(_rm())
