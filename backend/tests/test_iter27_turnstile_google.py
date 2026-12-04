"""Iteration 27 — Cloudflare Turnstile anti-bot + Google patient login."""
import os
import sys
import io
import uuid

import pytest
import pytest_asyncio
import requests

sys.path.insert(0, "/app/backend")

# Read REACT_APP_BACKEND_URL from frontend/.env
def _frontend_url():
    with open("/app/frontend/.env") as f:
        for ln in f:
            if ln.startswith("REACT_APP_BACKEND_URL="):
                return ln.split("=", 1)[1].strip().strip('"').rstrip("/")
    raise RuntimeError("REACT_APP_BACKEND_URL missing")

BASE_URL = _frontend_url()
TS_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"
PATIENT_EMAIL = "patient@keneya.gn"
PATIENT_PWD = "Passer123!"
DOCTOR_EMAIL = "dr.diallo@keneya.gn"
# .test is a reserved domain pydantic EmailStr rejects → use example.com
TEST_DOMAIN = "example.com"


@pytest.fixture(scope="module")
def http():
    return requests.Session()


# ------------------------------- LOGIN -------------------------------
def test_login_without_turnstile_rejected(http):
    r = http.post(f"{BASE_URL}/api/auth/login",
                  json={"email": PATIENT_EMAIL, "password": PATIENT_PWD})
    assert r.status_code == 400, r.text
    assert "anti-bot" in r.json()["detail"].lower()


def test_login_with_dummy_turnstile_ok(http):
    r = http.post(f"{BASE_URL}/api/auth/login",
                  json={"email": PATIENT_EMAIL, "password": PATIENT_PWD,
                        "turnstile_token": TS_TOKEN})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["email"] == PATIENT_EMAIL
    assert data["role"] == "patient"
    # httpOnly cookies set
    assert "access_token" in r.cookies


# ------------------------------- REGISTER -------------------------------
def test_register_without_turnstile_rejected(http):
    r = http.post(f"{BASE_URL}/api/auth/register",
                  json={"email": f"test_{uuid.uuid4().hex[:6]}@{TEST_DOMAIN}",
                        "password": "Passer123!", "name": "TEST User",
                        "birth_date": "1990-01-01"})
    assert r.status_code == 400, r.text
    assert "anti-bot" in r.json()["detail"].lower()


def test_register_with_turnstile_ok_and_cleanup(http):
    email = f"test_iter27_{uuid.uuid4().hex[:8]}@{TEST_DOMAIN}"
    r = http.post(f"{BASE_URL}/api/auth/register",
                  json={"email": email, "password": "Passer123!",
                        "name": "TEST Iter27", "birth_date": "1995-05-05",
                        "phone": "+22462000000", "turnstile_token": TS_TOKEN})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["email"].lower() == email.lower()
    assert data["role"] == "patient"

    # Cleanup
    from pymongo import MongoClient
    mc = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
    res = mc[os.environ.get("DB_NAME", "keneya_sante_guinee")].users.delete_one(
        {"email": email.lower()})
    assert res.deleted_count == 1


# ------------------------------- PRO REGISTER -------------------------------
def test_pro_register_without_turnstile_rejected(http):
    pro_email = f"test_pro_{uuid.uuid4().hex[:6]}@{TEST_DOMAIN}"
    files = {"license_file": ("license.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")}
    data = {
        "first_name": "TEST", "last_name": "Pro",
        "phone": "+22462000001", "email": pro_email,
        "password": "Passer123!", "specialty": "Généraliste",
        "onmg_number": "ONMG-TEST-1", "clinic_name": "Clinique Test",
        "commune": "Ratoma", "address": "Quartier test",
    }
    r = http.post(f"{BASE_URL}/api/pro/register", data=data, files=files)
    assert r.status_code == 400, r.text
    assert "anti-bot" in r.json()["detail"].lower()

    # Verify no user created before Turnstile check
    from pymongo import MongoClient
    mc = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
    u = mc[os.environ.get("DB_NAME", "keneya_sante_guinee")].users.find_one(
        {"email": pro_email.lower()})
    assert u is None


# ------------------------------- GOOGLE DISABLED -------------------------------
def test_google_returns_503_when_client_id_empty(http):
    r = http.post(f"{BASE_URL}/api/auth/google",
                  json={"credential": "ya29.fake.credential.string"})
    assert r.status_code == 503, r.text
    assert "google" in r.json()["detail"].lower()


# ------------------------------- UNIT: _google_patient -------------------------------
# Motor binds its client to the first running loop. pytest-asyncio opens a new
# loop per test, so we rebind database.db to a fresh AsyncIOMotorClient at the
# start of each async test (then auth._google_patient's `from database import db`
# — a module-level binding — must also be refreshed via importlib).
import importlib


@pytest.fixture
def fresh_db(monkeypatch):
    import database, auth
    from motor.motor_asyncio import AsyncIOMotorClient
    mc = AsyncIOMotorClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
    new_db = mc[os.environ.get("DB_NAME", "keneya_sante_guinee")]
    monkeypatch.setattr(database, "db", new_db)
    monkeypatch.setattr(auth, "db", new_db)
    yield new_db
    mc.close()


@pytest.mark.asyncio
async def test_google_patient_new_email_creates_patient(fresh_db):
    from auth import _google_patient
    db = fresh_db
    email = f"test_gnew_{uuid.uuid4().hex[:8]}@{TEST_DOMAIN}"
    info = {"email": email, "sub": "google-sub-new-1", "name": "TEST GNew",
            "email_verified": True}
    u = await _google_patient(info)
    try:
        assert u["email"].lower() == email.lower()
        assert u["role"] == "patient"
        assert u.get("google_sub") == "google-sub-new-1"
        assert u.get("password_hash") in (None, "")
    finally:
        await db.users.delete_one({"_id": u["_id"]})


@pytest.mark.asyncio
async def test_google_patient_existing_patient_links_sub(fresh_db):
    from auth import _google_patient
    db = fresh_db
    before = await db.users.find_one({"email": PATIENT_EMAIL})
    original = before.get("google_sub")
    try:
        await _google_patient({"email": PATIENT_EMAIL.upper(),
                               "sub": "gsub-link-xyz", "name": "P",
                               "email_verified": True})
        after = await db.users.find_one({"email": PATIENT_EMAIL})
        assert after.get("google_sub") == "gsub-link-xyz"
    finally:
        if original is None:
            await db.users.update_one({"email": PATIENT_EMAIL},
                                      {"$unset": {"google_sub": ""}})
        else:
            await db.users.update_one({"email": PATIENT_EMAIL},
                                      {"$set": {"google_sub": original}})


@pytest.mark.asyncio
async def test_google_patient_existing_non_patient_rejected(fresh_db):
    from fastapi import HTTPException
    from auth import _google_patient
    with pytest.raises(HTTPException) as exc:
        await _google_patient({"email": DOCTOR_EMAIL, "sub": "gsub-doc",
                               "name": "Dr", "email_verified": True})
    assert exc.value.status_code == 403
    assert "patient" in exc.value.detail.lower()
