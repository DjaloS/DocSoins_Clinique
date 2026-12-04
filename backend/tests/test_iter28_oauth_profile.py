"""Iteration 28 — Google OAuth patient flow + complete-oauth-profile endpoint."""
import os
import sys
import uuid
import asyncio
from datetime import datetime, timezone

import pytest
import pytest_asyncio
import requests

sys.path.insert(0, "/app/backend")

from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
import jwt as pyjwt


def _frontend_url():
    with open("/app/frontend/.env") as f:
        for ln in f:
            if ln.startswith("REACT_APP_BACKEND_URL="):
                return ln.split("=", 1)[1].strip().strip('"').rstrip("/")
    raise RuntimeError("REACT_APP_BACKEND_URL missing")


def _env(k):
    with open("/app/backend/.env") as f:
        for ln in f:
            if ln.startswith(f"{k}="):
                return ln.split("=", 1)[1].strip().strip('"')
    raise RuntimeError(f"{k} missing")


BASE_URL = _frontend_url()
JWT_SECRET = _env("JWT_SECRET")
MONGO_URL = _env("MONGO_URL")
DB_NAME = _env("DB_NAME")

PATIENT_EMAIL = "patient@keneya.gn"
DOCTOR_EMAIL = "dr.diallo@keneya.gn"


# ----------- helpers -----------
@pytest_asyncio.fixture
async def fresh_db():
    client = AsyncIOMotorClient(MONGO_URL)
    yield client[DB_NAME]
    client.close()


def mint_access(uid, email, role, ver=0, incomplete=False, exp_minutes=15):
    payload = {"sub": uid, "email": email, "role": role, "ver": ver,
               "is_profile_incomplete": incomplete,
               "exp": datetime.now(timezone.utc).timestamp() + exp_minutes * 60,
               "type": "access"}
    return pyjwt.encode(payload, JWT_SECRET, algorithm="HS256")


# ----------- 1. Google callback invalid token -----------
def test_google_callback_invalid_access_token():
    r = requests.post(f"{BASE_URL}/api/v1/auth/google/callback",
                      json={"access_token": "ya29.INVALID.ACCESS.TOKEN.xxxxxxxxxx"})
    assert r.status_code == 401, r.text
    assert "Google" in r.json()["detail"]


# ----------- 2. _google_patient unit -----------
@pytest.mark.asyncio
async def test_google_patient_creates_incomplete(fresh_db, monkeypatch):
    import database as database_mod
    import auth as auth_mod
    monkeypatch.setattr(database_mod, "db", fresh_db)
    monkeypatch.setattr(auth_mod, "db", fresh_db)

    email = f"test_oauth_{uuid.uuid4().hex[:8]}@gmail.com"
    try:
        doc = await auth_mod._google_patient({"email": email, "sub": "sub-123", "name": "Test OAuth"})
        assert doc["email"] == email
        assert doc["is_profile_incomplete"] is True
        assert doc["password_hash"] is None
        assert doc["role"] == "patient"
        assert doc["google_sub"] == "sub-123"
    finally:
        await fresh_db.users.delete_many({"email": email})


@pytest.mark.asyncio
async def test_google_patient_doctor_rejected(fresh_db, monkeypatch):
    import database as database_mod
    import auth as auth_mod
    monkeypatch.setattr(database_mod, "db", fresh_db)
    monkeypatch.setattr(auth_mod, "db", fresh_db)

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        await auth_mod._google_patient({"email": DOCTOR_EMAIL, "sub": "sub-x", "name": "x"})
    assert exc.value.status_code == 403


# ----------- 3. Simulated OAuth session: incomplete patient -----------
@pytest_asyncio.fixture
async def incomplete_patient(fresh_db):
    email = f"test_oauth_sim_{uuid.uuid4().hex[:8]}@example.com"
    res = await fresh_db.users.insert_one({
        "email": email, "password_hash": None, "name": "Sim OAuth",
        "phone": None, "birth_date": None, "role": "patient",
        "google_sub": "sub-sim", "is_profile_incomplete": True,
        "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    uid = str(res.inserted_id)
    token = mint_access(uid, email, "patient", 0, True)
    yield {"id": uid, "email": email, "token": token}
    await fresh_db.users.delete_one({"_id": ObjectId(uid)})


def test_jwt_includes_incomplete_claim(incomplete_patient):
    payload = pyjwt.decode(incomplete_patient["token"], JWT_SECRET, algorithms=["HS256"])
    assert payload["is_profile_incomplete"] is True
    assert payload["role"] == "patient"


def test_me_returns_incomplete_flag(incomplete_patient):
    r = requests.get(f"{BASE_URL}/api/auth/me",
                     headers={"Authorization": f"Bearer {incomplete_patient['token']}"})
    assert r.status_code == 200, r.text
    assert r.json().get("is_profile_incomplete") is True


def test_appointments_book_blocked_when_incomplete(incomplete_patient):
    r = requests.post(f"{BASE_URL}/api/appointments/book",
                      headers={"Authorization": f"Bearer {incomplete_patient['token']}"},
                      json={"slot_id": "any-slot", "mode": "IN_PERSON", "reason": "x"})
    assert r.status_code == 403, r.text
    assert "Complétez votre profil" in r.json()["detail"]


# ----------- 4. complete-oauth-profile -----------
def test_complete_profile_unauthenticated():
    r = requests.post(f"{BASE_URL}/api/v1/auth/complete-oauth-profile",
                      json={"phone": "+224620000000", "birthDate": "1990-05-12"})
    assert r.status_code == 401


def test_complete_profile_doctor_forbidden():
    # mint a doctor token with the real doctor
    import asyncio as _aio
    async def _get():
        client = AsyncIOMotorClient(MONGO_URL)
        try:
            u = await client[DB_NAME].users.find_one({"email": DOCTOR_EMAIL})
            return u
        finally:
            client.close()
    doc = _aio.run(_get())
    assert doc is not None
    token = mint_access(str(doc["_id"]), DOCTOR_EMAIL, "doctor", doc.get("token_version", 0), False)
    r = requests.post(f"{BASE_URL}/api/v1/auth/complete-oauth-profile",
                      headers={"Authorization": f"Bearer {token}"},
                      json={"phone": "+224620000000", "birthDate": "1990-05-12"})
    assert r.status_code == 403, r.text


def test_complete_profile_invalid_phone_short(incomplete_patient):
    r = requests.post(f"{BASE_URL}/api/v1/auth/complete-oauth-profile",
                      headers={"Authorization": f"Bearer {incomplete_patient['token']}"},
                      json={"phone": "12345678", "birthDate": "1990-05-12"})
    # pydantic min_length=8 accepts 12345678 (8 chars); guinea_local must raise 400
    assert r.status_code == 400, r.text


def test_complete_profile_invalid_phone_wrong_prefix(incomplete_patient):
    r = requests.post(f"{BASE_URL}/api/v1/auth/complete-oauth-profile",
                      headers={"Authorization": f"Bearer {incomplete_patient['token']}"},
                      json={"phone": "7XXXXXXXX", "birthDate": "1990-05-12"})
    assert r.status_code in (400, 422), r.text


def test_complete_profile_future_birth_date(incomplete_patient):
    future = (datetime.now(timezone.utc).date().replace(year=datetime.now().year + 1)).isoformat()
    r = requests.post(f"{BASE_URL}/api/v1/auth/complete-oauth-profile",
                      headers={"Authorization": f"Bearer {incomplete_patient['token']}"},
                      json={"phone": "+224620000000", "birthDate": future})
    assert r.status_code == 422, r.text


def test_complete_profile_valid(incomplete_patient):
    r = requests.post(f"{BASE_URL}/api/v1/auth/complete-oauth-profile",
                      headers={"Authorization": f"Bearer {incomplete_patient['token']}"},
                      json={"phone": "+224 620 00 00 00", "birthDate": "1990-05-12"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("is_profile_incomplete") is False
    assert data.get("phone") == "+224620000000"
    assert data.get("birth_date") == "1990-05-12"
    assert "password_hash" not in data

    # Verify persistence
    me = requests.get(f"{BASE_URL}/api/auth/me",
                      headers={"Authorization": f"Bearer {incomplete_patient['token']}"})
    assert me.status_code == 200
    body = me.json()
    assert body.get("is_profile_incomplete") is False
    assert body.get("phone") == "+224620000000"
    assert body.get("birth_date") == "1990-05-12"
