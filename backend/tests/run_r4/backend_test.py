"""Backend tests for walk-in patient search, create, register birth_date, profile update."""
import os
import re
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://docsoins-preview--3xiep77t.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

DOCTOR = {"email": "dr.diallo@keneya.gn", "password": "Passer123!"}
SECRET = {"email": "secretariat@keneya.gn", "password": "Passer123!"}
PATIENT = {"email": "patient@keneya.gn", "password": "Passer123!"}

created_patient_ids = []


def _login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"login failed {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def doctor():
    return _login(DOCTOR)


@pytest.fixture(scope="module")
def secretary():
    return _login(SECRET)


@pytest.fixture(scope="module")
def patient_session():
    return _login(PATIENT)


# ---------- Search ----------
class TestPatientSearch:
    def test_patient_forbidden(self, patient_session):
        r = patient_session.get(f"{API}/patients/search", params={"name": "Sylla"})
        assert r.status_code == 403

    def test_empty_criteria_400(self, doctor):
        r = doctor.get(f"{API}/patients/search", params={"name": "", "birth_date": "", "phone": ""})
        assert r.status_code == 400

    def test_short_phone_400(self, doctor):
        r = doctor.get(f"{API}/patients/search", params={"phone": "123"})
        assert r.status_code == 400

    def test_name_tokens_case_insensitive(self, doctor):
        r = doctor.get(f"{API}/patients/search", params={"name": "sylla aboubacar"})
        assert r.status_code == 200
        items = r.json()["items"]
        assert any("Aboubacar" in (i["name"] or "") and "Sylla" in (i["name"] or "") for i in items)

    def test_birth_date_exact(self, doctor):
        r = doctor.get(f"{API}/patients/search", params={"birth_date": "1990-05-14"})
        assert r.status_code == 200
        items = r.json()["items"]
        assert any(i["birth_date"] == "1990-05-14" and "Sylla" in (i["name"] or "") for i in items)

    def test_phone_digits_ignores_separators(self, doctor):
        r = doctor.get(f"{API}/patients/search", params={"phone": "620 00 00 03"})
        assert r.status_code == 200
        items = r.json()["items"]
        assert any("Sylla" in (i["name"] or "") for i in items), f"got {items}"

    def test_secretary_can_search(self, secretary):
        r = secretary.get(f"{API}/patients/search", params={"name": "Sylla"})
        assert r.status_code == 200


# ---------- Create walk-in ----------
class TestWalkInCreate:
    def test_create_walk_in(self, secretary):
        suffix = uuid.uuid4().hex[:8]
        payload = {
            "first_name": "TEST",
            "last_name": f"Walkin{suffix}",
            "birth_date": "1985-03-21",
            "phone": f"+22462{suffix[:7]}",
        }
        r = secretary.post(f"{API}/patients", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["name"] == f"TEST Walkin{suffix}"
        assert data["birth_date"] == "1985-03-21"
        assert data["email"] is None  # walk_in hides email
        created_patient_ids.append(data["id"])

        # Duplicate same name + birth_date -> 409
        r2 = secretary.post(f"{API}/patients", json=payload)
        assert r2.status_code == 409, r2.text

        # Verify searchable
        r3 = secretary.get(f"{API}/patients/search", params={"name": f"Walkin{suffix}"})
        assert r3.status_code == 200
        assert any(i["id"] == data["id"] for i in r3.json()["items"])

    def test_patient_cannot_create(self, patient_session):
        r = patient_session.post(f"{API}/patients", json={
            "first_name": "X", "last_name": "Y", "birth_date": "1990-01-01", "phone": "+224620000099"
        })
        assert r.status_code == 403


# ---------- Register birth_date required ----------
class TestRegister:
    def test_register_missing_birth_422(self):
        r = requests.post(f"{API}/auth/register", json={
            "email": f"test_{uuid.uuid4().hex[:8]}@test.com",
            "password": "Passer123!",
            "name": "TEST No Birth",
        }, timeout=15)
        assert r.status_code == 422, r.text

    def test_register_with_birth_ok(self):
        suffix = uuid.uuid4().hex[:8]
        email = f"test_{suffix}@test.com"
        r = requests.post(f"{API}/auth/register", json={
            "email": email,
            "password": "Passer123!",
            "name": f"TEST User {suffix}",
            "birth_date": "1992-07-15",
        }, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["birth_date"] == "1992-07-15"


# ---------- Patch /auth/me ----------
class TestProfileUpdate:
    def test_patient_update_profile_persists(self, patient_session):
        # Current state
        me = patient_session.get(f"{API}/auth/me").json()
        original = {"name": me["name"], "phone": me.get("phone"), "birth_date": me.get("birth_date")}

        new_phone = "+224620000003"
        new_birth = "1990-05-14"
        r = patient_session.patch(f"{API}/auth/me", json={
            "name": me["name"],
            "phone": new_phone,
            "birth_date": new_birth,
        })
        assert r.status_code == 200, r.text
        upd = r.json()
        assert upd["phone"] == new_phone
        assert upd["birth_date"] == new_birth

        # Verify via GET /auth/me (persistence)
        me2 = patient_session.get(f"{API}/auth/me").json()
        assert me2["phone"] == new_phone
        assert me2["birth_date"] == new_birth

        # Restore (ensure seed intact)
        patient_session.patch(f"{API}/auth/me", json=original)


# ---------- Billing with walk-in (patient_id optional) ----------
class TestBillingWalkIn:
    def test_cash_billing_for_walkin(self, secretary, doctor):
        suffix = uuid.uuid4().hex[:8]
        r = secretary.post(f"{API}/patients", json={
            "first_name": "TEST", "last_name": f"Caisse{suffix}",
            "birth_date": "1980-01-01", "phone": f"+22462{suffix[:7]}"
        })
        assert r.status_code == 200
        pid = r.json()["id"]
        pname = r.json()["name"]
        created_patient_ids.append(pid)

        me = doctor.get(f"{API}/auth/me").json()
        did = me["id"]

        r2 = secretary.post(f"{API}/billing/cash", json={
            "doctor_id": did,
            "patient_id": pid,
            "patient_name": pname,
            "amount_gnf": 50000,
            "amount_received_gnf": 50000,
            "service": "Consultation",
        })
        assert r2.status_code in (200, 201), r2.text


# ---------- Cleanup ----------
def teardown_module(module):
    """Best-effort cleanup of walk-in patients via admin."""
    try:
        s = _login({"email": "souleymaned441@gmail.com", "password": "Keneya2026!"})
        for pid in created_patient_ids:
            s.delete(f"{API}/admin/users/{pid}")
    except Exception as e:
        print(f"Cleanup skipped: {e}")
