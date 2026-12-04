"""Iteration 16: admin approve-doctor v1 + week agenda."""
import io
import os
import uuid
from datetime import datetime, timedelta

import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")

ADMIN = ("souleymaned441@gmail.com", "Keneya2026!")
DOCTOR = ("dr.diallo@keneya.gn", "Passer123!")
SECRETARY = ("secretariat@keneya.gn", "Passer123!")
PATIENT = ("patient@keneya.gn", "Passer123!")


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{BASE}/api/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def doctor():
    return _login(*DOCTOR)


@pytest.fixture(scope="module")
def secretary():
    return _login(*SECRETARY)


@pytest.fixture(scope="module")
def patient():
    return _login(*PATIENT)


@pytest.fixture(scope="module")
def pending_doctor():
    """Create a pending doctor via /api/pro/register with TEST_ prefix."""
    unique = uuid.uuid4().hex[:8]
    email = f"test_{unique}@example.org"
    pdf_bytes = b"%PDF-1.4\n%EOF"
    files = {"license_file": ("license.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    data = {
        "first_name": "TEST_First", "last_name": f"TEST_Last_{unique}",
        "phone": "+22462000000", "email": email, "password": "Passer123!",
        "specialty": "Médecine générale", "onmg_number": f"TEST-ONMG-{unique}",
        "clinic_name": f"TEST_Clinic_{unique}", "commune": "Kaloum", "address": "123 Rue TEST",
    }
    r = requests.post(f"{BASE}/api/pro/register", data=data, files=files, timeout=30)
    assert r.status_code == 200, f"pro register failed: {r.status_code} {r.text}"
    # Find doctor id
    s_admin = _login(*ADMIN)
    apps = s_admin.get(f"{BASE}/api/admin/doctor-applications").json()["items"]
    doc = next((a for a in apps if a.get("onmg_number") == data["onmg_number"]), None)
    assert doc, "pending doctor not in applications list"
    yield {"doctor_id": doc["id"], "user_id": doc["user_id"], "email": email,
           "clinic_id": doc.get("clinic_id"), "license_file_id": doc.get("license_file_id")}
    # Cleanup via direct Mongo (import inside to use async loop safely isn't trivial; use REST where possible)
    # We'll do cleanup in a separate teardown test at the end.


# ---------------- A. Approve endpoint auth matrix ----------------

class TestApproveAuth:
    def test_anon_401(self, pending_doctor):
        r = requests.post(f"{BASE}/api/v1/admin/doctors/{pending_doctor['doctor_id']}/approve", timeout=10)
        assert r.status_code in (401, 403), r.status_code

    def test_patient_403(self, patient, pending_doctor):
        r = patient.post(f"{BASE}/api/v1/admin/doctors/{pending_doctor['doctor_id']}/approve", timeout=10)
        assert r.status_code == 403, r.status_code

    def test_doctor_403(self, doctor, pending_doctor):
        r = doctor.post(f"{BASE}/api/v1/admin/doctors/{pending_doctor['doctor_id']}/approve", timeout=10)
        assert r.status_code == 403, r.status_code

    def test_secretary_403(self, secretary, pending_doctor):
        r = secretary.post(f"{BASE}/api/v1/admin/doctors/{pending_doctor['doctor_id']}/approve", timeout=10)
        assert r.status_code == 403, r.status_code

    def test_unknown_404(self, admin):
        r = admin.post(f"{BASE}/api/v1/admin/doctors/nonexistent-id-xyz/approve", timeout=10)
        assert r.status_code == 404, r.status_code


# ---------------- B. doctor-applications listing (before approve) ----------------
class TestApplicationsListing:
    def test_pending_in_list(self, admin, pending_doctor):
        r = admin.get(f"{BASE}/api/admin/doctor-applications")
        assert r.status_code == 200
        items = r.json()["items"]
        ids = [i["id"] for i in items]
        assert pending_doctor["doctor_id"] in ids
        row = next(i for i in items if i["id"] == pending_doctor["doctor_id"])
        assert row["is_verified_by_admin"] is False
        assert row.get("email") == pending_doctor["email"]
        assert row.get("license_file_id")

    def test_pending_not_in_public_directory(self, pending_doctor):
        r = requests.get(f"{BASE}/api/doctors", timeout=15)
        assert r.status_code == 200
        ids = [d["id"] for d in r.json()["items"]]
        assert pending_doctor["doctor_id"] not in ids

    def test_pending_not_bookable_public_detail(self, pending_doctor):
        r = requests.get(f"{BASE}/api/doctors/{pending_doctor['doctor_id']}", timeout=10)
        assert r.status_code == 404


# ---------------- C. Approve flow ----------------
class TestApproveFlow:
    def test_approve_200(self, admin, pending_doctor):
        r = admin.post(f"{BASE}/api/v1/admin/doctors/{pending_doctor['doctor_id']}/approve", timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["status"] == "ACTIVE"
        assert data["is_verified_by_admin"] is True
        assert "email_sent" in data

    def test_approved_in_public_directory(self, pending_doctor):
        r = requests.get(f"{BASE}/api/doctors", timeout=15)
        ids = [d["id"] for d in r.json()["items"]]
        assert pending_doctor["doctor_id"] in ids

    def test_approved_public_detail(self, pending_doctor):
        r = requests.get(f"{BASE}/api/doctors/{pending_doctor['doctor_id']}", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d.get("is_verified_by_admin") is True

    def test_approved_has_slots(self, pending_doctor):
        # Default schedule should generate slots within 28 days
        today = datetime.utcnow().date()
        for i in range(14):
            date = (today + timedelta(days=i)).strftime("%Y-%m-%d")
            r = requests.get(f"{BASE}/api/slots", params={"doctor_id": pending_doctor["doctor_id"], "date": date})
            if r.status_code == 200 and r.json():
                return
        pytest.fail("No slots generated after approval")

    def test_removed_from_applications(self, admin, pending_doctor):
        r = admin.get(f"{BASE}/api/admin/doctor-applications")
        ids = [i["id"] for i in r.json()["items"]]
        assert pending_doctor["doctor_id"] not in ids


# ---------------- D. Reject flow (needs new pending doctor) ----------------
class TestRejectFlow:
    def test_reject_requires_reason(self, admin):
        # Create pending doctor
        unique = uuid.uuid4().hex[:8]
        email = f"test_reject_{unique}@example.org"
        pdf_bytes = b"%PDF-1.4\n%EOF"
        files = {"license_file": ("license.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
        data = {
            "first_name": "TEST_Rej", "last_name": f"TEST_Rej_{unique}",
            "phone": "+22462000111", "email": email, "password": "Passer123!",
            "specialty": "Pédiatrie", "onmg_number": f"TEST-REJ-{unique}",
            "clinic_name": f"TEST_RejClinic_{unique}", "commune": "Matam", "address": "321 TEST",
        }
        r = requests.post(f"{BASE}/api/pro/register", data=data, files=files, timeout=30)
        assert r.status_code == 200
        apps = admin.get(f"{BASE}/api/admin/doctor-applications").json()["items"]
        did = next(a["id"] for a in apps if a["onmg_number"] == data["onmg_number"])

        # Reject without reason => 400
        r = admin.post(f"{BASE}/api/admin/doctors/{did}/verify", json={"approve": False, "reason": ""})
        assert r.status_code == 400
        # Reject with reason => 200
        r = admin.post(f"{BASE}/api/admin/doctors/{did}/verify", json={"approve": False, "reason": "Pièces manquantes"})
        assert r.status_code == 200
        assert r.json()["status"] == "REJECTED"
        # Removed from applications
        apps = admin.get(f"{BASE}/api/admin/doctor-applications").json()["items"]
        assert did not in [a["id"] for a in apps]


# ---------------- E. Week agenda ----------------
class TestWeekAgenda:
    def _doctor_id(self, s):
        r = requests.get(f"{BASE}/api/doctors", timeout=15)
        items = r.json()["items"]
        d = next((d for d in items if "Diallo" in d.get("name", "")), None)
        assert d, "Dr Diallo not found"
        return d["id"]

    def test_doctor_week_own(self, doctor):
        did = self._doctor_id(doctor)
        start = datetime.utcnow().strftime("%Y-%m-%d")
        r = doctor.get(f"{BASE}/api/schedules/{did}/week", params={"start": start})
        assert r.status_code == 200, r.text
        data = r.json()
        assert len(data["days"]) == 7
        assert data["days"][0]["weekday"] == 0  # Monday first
        # Day 6 should be closed (Sunday) per default schedule
        assert data["days"][6]["closed_reason"] in ("Fermé", "Date fermée")
        # Items should include state
        any_slot = next((it for d in data["days"] for it in d["items"]), None)
        if any_slot:
            assert any_slot["state"] in ("free", "booked", "past")

    def test_secretary_cabinet_access(self, secretary):
        did = self._doctor_id(secretary)
        start = datetime.utcnow().strftime("%Y-%m-%d")
        r = secretary.get(f"{BASE}/api/schedules/{did}/week", params={"start": start})
        assert r.status_code == 200

    def test_patient_forbidden(self, patient):
        start = datetime.utcnow().strftime("%Y-%m-%d")
        r = requests.get(f"{BASE}/api/doctors", timeout=10)
        did = r.json()["items"][0]["id"]
        r = patient.get(f"{BASE}/api/schedules/{did}/week", params={"start": start})
        assert r.status_code == 403

    def test_bad_start(self, doctor):
        did = self._doctor_id(doctor)
        r = doctor.get(f"{BASE}/api/schedules/{did}/week", params={"start": "not-a-date"})
        assert r.status_code == 400


# ---------------- F. Cleanup TEST_ data ----------------
def test_cleanup_TEST_data(admin):
    """Clean up TEST_ users and doctors (and their clinics / slots / files)."""
    import pymongo
    mongo_url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    db_name = os.environ.get("DB_NAME", "keneya_sante_guinee")
    client = pymongo.MongoClient(mongo_url)
    db = client[db_name]
    # find TEST_ doctors
    test_doctors = list(db.doctors.find({"$or": [
        {"name": {"$regex": "^Dr. TEST_"}},
        {"onmg_number": {"$regex": "^TEST-"}},
    ]}, {"id": 1, "user_id": 1, "clinic_id": 1, "license_file_id": 1}))
    for d in test_doctors:
        db.slots.delete_many({"doctor_id": d["id"]})
        if d.get("clinic_id"):
            db.clinics.delete_one({"id": d["clinic_id"]})
        if d.get("license_file_id"):
            db.files.delete_one({"id": d["license_file_id"]})
        if d.get("user_id"):
            try:
                from bson import ObjectId
                db.users.delete_one({"_id": ObjectId(d["user_id"])})
            except Exception:
                pass
    db.doctors.delete_many({"$or": [
        {"name": {"$regex": "^Dr. TEST_"}},
        {"onmg_number": {"$regex": "^TEST-"}},
    ]})
    # Also delete appointments with TEST_ patient_name (any that were created)
    db.appointments.delete_many({"patient_name": {"$regex": "^TEST_"}})
    print(f"Cleaned {len(test_doctors)} TEST_ doctors")
