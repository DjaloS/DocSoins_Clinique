"""Iteration 10 backend tests — cabinet scoping (clinic_id), clinics admin, prescriptions doc."""
import os
import uuid
import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE}/api"

ADMIN = ("souleymaned441@gmail.com", "Keneya2026!")
DOCTOR = ("dr.diallo@keneya.gn", "Passer123!")
SECRET = ("secretariat@keneya.gn", "Passer123!")
PATIENT = ("patient@keneya.gn", "Passer123!")

DIALLO_DOCTOR_ID = "0c485e68-b77c-40e5-8703-c0270393a379"


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login {email}: {r.status_code} {r.text}"
    return s, r.json().get("access_token") or r.json().get("token")


@pytest.fixture(scope="module")
def admin():
    s, _ = _login(*ADMIN); return s


@pytest.fixture(scope="module")
def doctor():
    s, _ = _login(*DOCTOR); return s


@pytest.fixture(scope="module")
def secretary():
    s, _ = _login(*SECRET); return s


@pytest.fixture(scope="module")
def patient():
    s, _ = _login(*PATIENT); return s


# ---------------- Clinics admin ----------------
def test_admin_list_clinics(admin):
    r = admin.get(f"{API}/admin/clinics")
    assert r.status_code == 200
    items = r.json()["items"]
    names = [c["name"] for c in items]
    assert "Centre Médical de Kaloum" in names


def test_admin_create_update_clinic(admin):
    name = f"TEST_Clinic_{uuid.uuid4().hex[:6]}"
    r = admin.post(f"{API}/admin/clinics", json={
        "name": name, "quartier": "Taouyah", "commune": "Ratoma", "ville": "Conakry",
        "phone": "+224600000000", "email": "x@y.gn", "approval_number": "AG-TEST-01",
    })
    assert r.status_code == 200
    cid = r.json()["id"]
    r2 = admin.patch(f"{API}/admin/clinics/{cid}", json={
        "name": name + "_U", "quartier": "Taouyah", "commune": "Ratoma",
        "ville": "Conakry", "phone": "+224600000001", "email": "", "approval_number": "AG-TEST-02",
    })
    assert r2.status_code == 200
    assert r2.json()["approval_number"] == "AG-TEST-02"
    # cleanup via raw mongo not possible, keep as TEST_
    return cid


def test_admin_list_secretaries(admin):
    r = admin.get(f"{API}/admin/secretaries")
    assert r.status_code == 200
    items = r.json()["items"]
    assert any(s["email"] == "secretariat@keneya.gn" for s in items)
    sec = next(s for s in items if s["email"] == "secretariat@keneya.gn")
    assert sec.get("clinic_id"), "Secretary should be attached to a clinic"


def test_admin_patch_doctor_onmg(admin):
    r = admin.patch(f"{API}/admin/doctors/{DIALLO_DOCTOR_ID}", json={"onmg_number": "ONMG-TEST-42"})
    assert r.status_code == 200
    assert r.json()["onmg_number"] == "ONMG-TEST-42"


# ---------------- /clinics/mine ----------------
def test_clinics_mine_secretary(secretary):
    r = secretary.get(f"{API}/clinics/mine")
    assert r.status_code == 200
    data = r.json()
    assert data["clinic"] and data["clinic"]["name"] == "Centre Médical de Kaloum"
    ids = [d["id"] for d in data["doctors"]]
    assert DIALLO_DOCTOR_ID in ids
    # Should only contain cabinet doctors — Dr. Diallo is the only one
    assert len(data["doctors"]) == 1


def test_clinics_mine_doctor(doctor):
    r = doctor.get(f"{API}/clinics/mine")
    assert r.status_code == 200
    data = r.json()
    assert data["clinic"]["name"] == "Centre Médical de Kaloum"


# ---------------- Cabinet scoping on billing ----------------
def _other_doctor_id(admin):
    r = admin.get(f"{API}/admin/doctors"); r.raise_for_status()
    for d in r.json()["items"]:
        if d["id"] != DIALLO_DOCTOR_ID:
            return d["id"]
    raise RuntimeError("no other doctor")


def test_cash_other_cabinet_forbidden(secretary, admin):
    other = _other_doctor_id(admin)
    r = secretary.post(f"{API}/billing/cash", json={
        "doctor_id": other, "amount_gnf": 1000, "amount_received_gnf": 1000,
        "patient_name": "TEST_patient",
    })
    assert r.status_code == 403
    assert "cabinet" in r.text.lower()


def test_push_ussd_other_cabinet_forbidden(secretary, admin):
    other = _other_doctor_id(admin)
    r = secretary.post(f"{API}/billing/push-ussd", json={
        "doctor_id": other, "amount_gnf": 1000, "method": "ORANGE_MONEY",
        "phone": "+224600000000", "patient_name": "TEST_patient",
    })
    assert r.status_code == 403


def test_journal_other_cabinet_forbidden(secretary, admin):
    other = _other_doctor_id(admin)
    r = secretary.get(f"{API}/billing/journal", params={"doctor_id": other})
    assert r.status_code == 403


def test_journal_close_other_cabinet_forbidden(secretary, admin):
    other = _other_doctor_id(admin)
    r = secretary.post(f"{API}/billing/journal/close", json={"doctor_id": other})
    assert r.status_code == 403


def test_monthly_report_other_cabinet_forbidden(secretary, admin):
    other = _other_doctor_id(admin)
    r = secretary.get(f"{API}/billing/monthly-report", params={"doctor_id": other, "month": "2026-01"})
    assert r.status_code == 403


def test_invoices_list_scoped(secretary, admin):
    # no doctor_id -> only own cabinet
    r = secretary.get(f"{API}/billing/invoices")
    assert r.status_code == 200
    other = _other_doctor_id(admin)
    for inv in r.json()["items"]:
        assert inv["doctor_id"] != other


def test_journals_list_scoped(secretary, admin):
    r = secretary.get(f"{API}/billing/journals")
    assert r.status_code == 200
    other = _other_doctor_id(admin)
    for j in r.json()["items"]:
        assert j["doctor_id"] != other


# ---------------- Own-cabinet cash flow regression ----------------
def test_cash_own_cabinet_ok(secretary):
    r = secretary.post(f"{API}/billing/cash", json={
        "doctor_id": DIALLO_DOCTOR_ID, "amount_gnf": 150000, "amount_received_gnf": 150000,
        "patient_name": "TEST_RegressCash",
    })
    assert r.status_code == 200, r.text
    inv = r.json()
    assert inv["status"] == "SUCCESSFUL"
    # Get invoice back
    r2 = secretary.get(f"{API}/billing/invoices/{inv['id']}")
    assert r2.status_code == 200
    # Journal
    r3 = secretary.get(f"{API}/billing/journal", params={"doctor_id": DIALLO_DOCTOR_ID})
    assert r3.status_code == 200
    assert r3.json()["total_cash"] >= 150000


# ---------------- Prescriptions document ----------------
def _create_prescription(doctor_session):
    # patient_id = patient@keneya.gn user id — fetch via /auth/me as patient? Admin can list via users?
    me = requests.Session()
    r = me.post(f"{API}/auth/login", json={"email": PATIENT[0], "password": PATIENT[1]})
    assert r.status_code == 200
    rm = me.get(f"{API}/auth/me"); rm.raise_for_status()
    patient_oid = rm.json().get("id") or rm.json().get("_id")
    r = doctor_session.post(f"{API}/prescriptions", json={
        "patient_id": patient_oid, "patient_name": "Aboubacar Sylla",
        "items": [{"name": "TEST_Paracetamol 500mg", "dosage": "1 cp", "duration": "3j"}],
        "notes": "TEST",
    })
    assert r.status_code == 200, r.text
    return r.json(), patient_oid


def test_prescription_document_doctor(doctor):
    rx, _ = _create_prescription(doctor)
    r = doctor.get(f"{API}/prescriptions/{rx['id']}/document")
    assert r.status_code == 200
    d = r.json()
    assert d["items"] and d["items"][0]["name"].startswith("TEST_")
    assert d["clinic"] and d["clinic"]["name"] == "Centre Médical de Kaloum"
    assert d["doctor"] and "name" in d["doctor"]
    assert "patient_birth_date" in d


def test_prescription_document_patient(doctor, patient):
    rx, _ = _create_prescription(doctor)
    r = patient.get(f"{API}/prescriptions/{rx['id']}/document")
    assert r.status_code == 200


def test_prescription_document_secretary_forbidden(doctor, secretary):
    rx, _ = _create_prescription(doctor)
    r = secretary.get(f"{API}/prescriptions/{rx['id']}/document")
    assert r.status_code == 403


# ---------------- Patient-history still works ----------------
def test_patient_history_secretary_ok(secretary):
    # Need patient_id — use the public patient user id
    me = requests.Session()
    me.post(f"{API}/auth/login", json={"email": PATIENT[0], "password": PATIENT[1]})
    rm = me.get(f"{API}/auth/me"); rm.raise_for_status()
    pid = rm.json().get("id") or rm.json().get("_id")
    r = secretary.get(f"{API}/patients/{pid}/history", params={"doctor_id": DIALLO_DOCTOR_ID})
    assert r.status_code == 200


def test_patient_history_secretary_other_cabinet_forbidden(secretary, admin):
    me = requests.Session()
    me.post(f"{API}/auth/login", json={"email": PATIENT[0], "password": PATIENT[1]})
    rm = me.get(f"{API}/auth/me"); rm.raise_for_status()
    pid = rm.json().get("id") or rm.json().get("_id")
    other = _other_doctor_id(admin)
    r = secretary.get(f"{API}/patients/{pid}/history", params={"doctor_id": other})
    assert r.status_code == 403
