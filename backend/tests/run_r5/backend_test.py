"""Backend tests for patient history endpoint (cabinet-scoped)."""
import os
import uuid
import pytest
import requests
from datetime import datetime, timezone

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else "https://docsoins-preview--3xiep77t.preview.emergentagent.com"
API = f"{BASE}/api"

DR = ("dr.diallo@keneya.gn", "Passer123!")
SEC = ("secretariat@keneya.gn", "Passer123!")
PAT = ("patient@keneya.gn", "Passer123!")
ADMIN = ("souleymaned441@gmail.com", "Keneya2026!")

DR_DIALLO_ID = "0c485e68-b77c-40e5-8703-c0270393a379"


def login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    me = s.get(f"{API}/auth/me", timeout=15)
    assert me.status_code == 200, me.text
    return s, me.json()


@pytest.fixture(scope="module")
def doctor_sess():
    s, u = login(*DR)
    return s, u


@pytest.fixture(scope="module")
def secretary_sess():
    s, u = login(*SEC)
    return s, u


@pytest.fixture(scope="module")
def patient_sess():
    s, u = login(*PAT)
    return s, u


@pytest.fixture(scope="module")
def patient_id(patient_sess):
    s, u = patient_sess
    return u["id"]


@pytest.fixture(scope="module")
def other_doctor_id(doctor_sess):
    # Pick a doctor that is NOT Dr. Diallo (preferably Dr. Ibrahima Sow)
    s, _ = doctor_sess
    r = s.get(f"{API}/doctors", timeout=15)
    assert r.status_code == 200
    items = r.json().get("items", r.json())
    other = None
    for d in items:
        if d["id"] != DR_DIALLO_ID:
            if "Ibrahima" in d.get("name", "") or "Sow" in d.get("name", ""):
                other = d["id"]; break
            other = other or d["id"]
    assert other, "No other doctor found"
    return other


# ---------- Access & scoping ----------

def test_patient_role_forbidden(patient_sess, patient_id):
    s, _ = patient_sess
    r = s.get(f"{API}/patients/{patient_id}/history", timeout=15)
    assert r.status_code == 403


def test_doctor_history_ignores_doctor_id_param(doctor_sess, patient_id, other_doctor_id):
    s, _ = doctor_sess
    # Pass another doctor_id -- should be ignored for doctor role; returns own cabinet
    r = s.get(f"{API}/patients/{patient_id}/history", params={"doctor_id": other_doctor_id}, timeout=15)
    assert r.status_code == 200, r.text
    body = r.json()
    assert "appointments" in body and isinstance(body["appointments"], list)
    assert len(body["appointments"]) <= 5
    assert "invoices" in body and isinstance(body["invoices"], list)
    assert len(body["invoices"]) <= 5
    # Doctor sees prescriptions
    assert body.get("prescriptions") is not None
    assert isinstance(body["prescriptions"], list)
    assert len(body["prescriptions"]) <= 5


def test_secretary_missing_doctor_id_returns_400(secretary_sess, patient_id):
    s, _ = secretary_sess
    r = s.get(f"{API}/patients/{patient_id}/history", timeout=15)
    assert r.status_code == 400


def test_secretary_other_doctor_returns_403(secretary_sess, patient_id, other_doctor_id):
    s, _ = secretary_sess
    r = s.get(f"{API}/patients/{patient_id}/history", params={"doctor_id": other_doctor_id}, timeout=15)
    assert r.status_code == 403
    assert "cabinet" in (r.json().get("detail") or "").lower()


def test_secretary_own_cabinet_ok_no_prescriptions(secretary_sess, patient_id):
    s, _ = secretary_sess
    r = s.get(f"{API}/patients/{patient_id}/history", params={"doctor_id": DR_DIALLO_ID}, timeout=15)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["prescriptions"] is None, "Secretary MUST NOT see prescriptions"
    assert isinstance(body["appointments"], list)
    assert isinstance(body["invoices"], list)


# ---------- Cross-cabinet leakage ----------

def test_no_cross_cabinet_leakage(doctor_sess, secretary_sess, patient_sess, patient_id, other_doctor_id):
    """Book an appointment as patient on a slot of ANOTHER doctor, then ensure
    Dr. Diallo and his secretary do NOT see it in their history."""
    s_pat, _ = patient_sess
    s_dr, _ = doctor_sess
    s_sec, _ = secretary_sess

    # Find an available slot for other_doctor_id
    sl = s_pat.get(f"{API}/slots", params={"doctor_id": other_doctor_id}, timeout=15)
    assert sl.status_code == 200
    slots = sl.json().get("items", [])
    booked_appt_id = None
    if slots:
        r = s_pat.post(f"{API}/appointments/book",
                       json={"slot_id": slots[0]["id"], "mode": "IN_PERSON", "reason": "TEST_cross_cabinet"},
                       timeout=15)
        if r.status_code == 200:
            booked_appt_id = r.json().get("id")

    # Dr. Diallo view - must NOT contain the other-doctor appointment
    r = s_dr.get(f"{API}/patients/{patient_id}/history", timeout=15)
    assert r.status_code == 200
    appts = r.json()["appointments"]
    ids = [a.get("id") for a in appts]
    if booked_appt_id:
        assert booked_appt_id not in ids, f"LEAK: other-doctor appt {booked_appt_id} appeared in Dr. Diallo's history"
    for a in appts:
        if a.get("doctor_name"):
            assert "Diallo" in a["doctor_name"], f"LEAK doctor view: {a}"

    # Secretary view
    r2 = s_sec.get(f"{API}/patients/{patient_id}/history", params={"doctor_id": DR_DIALLO_ID}, timeout=15)
    assert r2.status_code == 200
    ids2 = [a.get("id") for a in r2.json()["appointments"]]
    if booked_appt_id:
        assert booked_appt_id not in ids2, "LEAK: other-doctor appt leaked into secretary's history"


# ---------- 404 cabinet ----------

def test_secretary_invalid_doctor_id_in_doctor_ids_but_not_in_doctors(secretary_sess, patient_id):
    s, _ = secretary_sess
    # Random non-existent id: must 403 (not in doctor_ids) rather than 404
    fake = str(uuid.uuid4())
    r = s.get(f"{API}/patients/{patient_id}/history", params={"doctor_id": fake}, timeout=15)
    assert r.status_code == 403


# ---------- Prescription scoping (doctor sees only own) ----------

def test_doctor_prescriptions_only_own(doctor_sess, patient_id):
    s, u = doctor_sess
    r = s.get(f"{API}/patients/{patient_id}/history", timeout=15)
    assert r.status_code == 200
    body = r.json()
    for p in body.get("prescriptions") or []:
        # doctor_name should match the doctor's own user name
        name = p.get("doctor_name", "")
        assert "Diallo" in name or name == "", f"Prescription from other doctor leaked: {p}"
