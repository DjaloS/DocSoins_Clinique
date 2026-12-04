"""Iteration 21 — offline-first prescriptions, client_ref idempotency, lengo-webhook."""
import os
import uuid
import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else None
# Fallback to frontend .env
if not BASE:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE = line.split("=", 1)[1].strip().rstrip("/")

DOCTOR = ("dr.diallo@keneya.gn", "Passer123!")
SECRETARY = ("secretariat@keneya.gn", "Passer123!")
PATIENT = ("patient@keneya.gn", "Passer123!")


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE}/api/auth/login", json={"email": email, "password": pw}, timeout=20)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return s, r.json()


@pytest.fixture(scope="module")
def doctor():
    return login(*DOCTOR)


@pytest.fixture(scope="module")
def secretary():
    return login(*SECRETARY)


@pytest.fixture(scope="module")
def patient():
    return login(*PATIENT)


# --------- Offline Key ---------
def test_offline_key_doctor_200(doctor):
    s, _ = doctor
    r = s.get(f"{BASE}/api/v1/prescriptions/offline-key")
    assert r.status_code == 200
    key = r.json()["key"]
    import base64
    raw = base64.b64decode(key)
    assert len(raw) == 32


def test_offline_key_stable_across_logins():
    s1, _ = login(*DOCTOR)
    k1 = s1.get(f"{BASE}/api/v1/prescriptions/offline-key").json()["key"]
    s2, _ = login(*DOCTOR)
    k2 = s2.get(f"{BASE}/api/v1/prescriptions/offline-key").json()["key"]
    assert k1 == k2


def test_offline_key_forbidden_patient(patient):
    s, _ = patient
    r = s.get(f"{BASE}/api/v1/prescriptions/offline-key")
    assert r.status_code == 403


def test_offline_key_forbidden_secretary(secretary):
    s, _ = secretary
    r = s.get(f"{BASE}/api/v1/prescriptions/offline-key")
    assert r.status_code == 403


# --------- Prescription v1 + client_ref idempotency ---------
@pytest.fixture(scope="module")
def patient_id(patient):
    s, me = patient
    # /auth/me returns user id
    r = s.get(f"{BASE}/api/auth/me")
    return r.json()["id"], r.json()["name"]


def _rx_payload(pid, pname, ref=None):
    return {
        "patient_id": pid,
        "patient_name": pname,
        "items": [{"name": "Paracétamol 500mg", "dosage": "1 cp x 3/j", "duration": "5j", "instructions": "TEST_iter21"}],
        "notes": "TEST_iter21 offline",
        "client_ref": ref,
    }


def test_v1_create_with_client_ref_idempotent(doctor, patient_id):
    s, _ = doctor
    pid, pname = patient_id
    ref = f"TEST_iter21_{uuid.uuid4().hex[:12]}"
    payload = _rx_payload(pid, pname, ref)
    r1 = s.post(f"{BASE}/api/v1/prescriptions", json=payload)
    assert r1.status_code == 200, r1.text
    id1 = r1.json()["id"]
    r2 = s.post(f"{BASE}/api/v1/prescriptions", json=payload)
    assert r2.status_code == 200
    id2 = r2.json()["id"]
    assert id1 == id2, "client_ref idempotency broken"


def test_v1_create_without_client_ref(doctor, patient_id):
    s, _ = doctor
    pid, pname = patient_id
    r = s.post(f"{BASE}/api/v1/prescriptions", json=_rx_payload(pid, pname, None))
    assert r.status_code == 200
    assert r.json()["id"]


def test_legacy_post_still_works(doctor, patient_id):
    s, _ = doctor
    pid, pname = patient_id
    r = s.post(f"{BASE}/api/prescriptions", json=_rx_payload(pid, pname, None))
    assert r.status_code == 200
    assert "code" in r.json()


# --------- Lengo webhook ---------
def test_lengo_webhook_503_when_not_configured():
    r = requests.post(f"{BASE}/api/billing/lengo-webhook", json={"pay_id": "x"}, timeout=15)
    assert r.status_code == 503


# --------- Secretary push-ussd simulated flow ---------
def test_push_ussd_simulated(secretary, doctor):
    s_sec, _ = secretary
    # Need doctor_id (doctors.id). Fetch from doctor's profile
    s_doc, _ = doctor
    me_doc = s_doc.get(f"{BASE}/api/doctors/me").json()
    did = me_doc["id"]
    body = {
        "doctor_id": did, "amount_gnf": 50000, "method": "ORANGE_MONEY",
        "phone": "620000000", "patient_name": "TEST_iter21 Patient",
    }
    r = s_sec.post(f"{BASE}/api/billing/push-ussd", json=body)
    assert r.status_code == 200, r.text
    inv = r.json()
    assert inv["status"] == "PENDING"
    assert inv.get("provider") == "SIMULATED"
    assert inv["ussd_code"] == "*144#"
    # Poll ~8s for simulated callback
    import time
    inv_id = inv["id"]
    final = None
    for _ in range(16):
        time.sleep(0.6)
        g = s_sec.get(f"{BASE}/api/billing/invoices/{inv_id}")
        if g.status_code == 200 and g.json()["status"] in ("SUCCESSFUL", "FAILED"):
            final = g.json()
            break
    assert final is not None, "Simulated callback never fired"


def test_cash_payment(secretary, doctor):
    s_sec, _ = secretary
    s_doc, _ = doctor
    me_doc = s_doc.get(f"{BASE}/api/doctors/me").json()
    did = me_doc["id"]
    body = {
        "doctor_id": did, "amount_gnf": 25000, "amount_received_gnf": 30000,
        "patient_name": "TEST_iter21 Cash",
    }
    r = s_sec.post(f"{BASE}/api/billing/cash", json=body)
    assert r.status_code == 200, r.text
    inv = r.json()
    assert inv["status"] == "SUCCESSFUL"
    assert inv["change_gnf"] == 5000
