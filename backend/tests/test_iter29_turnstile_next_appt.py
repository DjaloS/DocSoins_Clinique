"""Iteration 29 — Verify real Cloudflare Turnstile secret rejects invalid tokens + Next Appointment card.

Scope:
- POST /api/auth/login without turnstile_token -> 400 "Vérification anti-bot requise".
- POST /api/auth/login with fake token -> 400 "Vérification anti-bot échouée".
- Mint JWT for patient@keneya.gn and verify /appointments/mine shape used by NextAppointment.jsx.
"""
import os
import sys
import jwt
import time
import uuid
import pytest
import requests
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")

BASE_URL = os.environ["REACT_APP_BACKEND_URL"] = os.environ.get(
    "REACT_APP_BACKEND_URL") or Path("/app/frontend/.env").read_text().split(
    "REACT_APP_BACKEND_URL=")[1].splitlines()[0].strip()
API = f"{BASE_URL.rstrip('/')}/api"
JWT_SECRET = os.environ["JWT_SECRET"]
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

PATIENT_EMAIL = "patient@keneya.gn"


# ---------- Fixtures ----------
@pytest.fixture(scope="module")
def db():
    return MongoClient(MONGO_URL)[DB_NAME]


@pytest.fixture(scope="module")
def patient_user(db):
    u = db.users.find_one({"email": PATIENT_EMAIL})
    assert u, f"Seed patient {PATIENT_EMAIL} missing"
    return u


@pytest.fixture(scope="module")
def patient_token(patient_user):
    """Mint a valid access token using JWT_SECRET for patient."""
    uid = patient_user["id"] if "id" in patient_user else str(patient_user.get("_id"))
    payload = {
        "sub": uid,
        "email": patient_user["email"],
        "role": "patient",
        "ver": int(patient_user.get("token_version", 0) or 0),
        "is_profile_incomplete": bool(patient_user.get("is_profile_incomplete", False)),
        "type": "access",
        "exp": int(time.time()) + 3600,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


@pytest.fixture(scope="module")
def patient_session(patient_token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {patient_token}",
                      "Content-Type": "application/json"})
    return s


# ---------- Turnstile real secret guards ----------
class TestTurnstileRealSecret:
    def test_login_missing_turnstile_token_400(self):
        r = requests.post(f"{API}/auth/login",
                          json={"email": PATIENT_EMAIL, "password": "Passer123!"}, timeout=15)
        assert r.status_code == 400, r.text
        assert "anti-bot" in r.json().get("detail", "").lower()

    def test_login_fake_turnstile_token_400(self):
        r = requests.post(f"{API}/auth/login",
                          json={"email": PATIENT_EMAIL, "password": "Passer123!",
                                "turnstile_token": "XXXX.DUMMY.TOKEN.XXXX"}, timeout=15)
        assert r.status_code == 400, r.text
        detail = r.json().get("detail", "")
        assert "échou" in detail.lower() or "anti-bot" in detail.lower(), detail

    def test_register_missing_turnstile_token_400(self):
        r = requests.post(f"{API}/auth/register", json={
            "name": "TEST Turnstile", "email": f"test_ts_{uuid.uuid4().hex[:8]}@example.com",
            "password": "Passer123!", "phone": "+224620000000",
            "birth_date": "1990-01-01"}, timeout=15)
        assert r.status_code == 400, r.text


# ---------- /auth/me + /appointments/mine (used by NextAppointment) ----------
class TestNextAppointmentApi:
    def test_me_endpoint_with_minted_token(self, patient_session):
        r = patient_session.get(f"{API}/auth/me", timeout=15)
        assert r.status_code == 200, r.text
        me = r.json()
        assert me["email"] == PATIENT_EMAIL
        assert me["role"] == "patient"
        assert me.get("is_profile_incomplete") is not True

    def test_appointments_mine_shape(self, patient_session):
        r = patient_session.get(f"{API}/appointments/mine", timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "items" in data and isinstance(data["items"], list)
        # Validate fields used by NextAppointment.jsx on any upcoming item
        for a in data["items"]:
            for key in ("date", "start_time", "doctor_name", "status", "is_upcoming"):
                assert key in a, f"missing {key} in {a}"

    def test_slots_endpoint_available(self, patient_session, db):
        doc = db.doctors.find_one({})
        assert doc, "no doctor seed"
        r = patient_session.get(f"{API}/slots",
                                params={"doctor_id": doc["id"]}, timeout=15)
        assert r.status_code == 200, r.text
        assert "items" in r.json()
