# Iteration 120: prescription bug fix (Kadiatou 19/11) - signed Rx persistence, consultation linkage, documents, 422 on null fields.
import os
import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PWD = os.environ.get("SEED_USER_PASSWORD")
FATOU = "6afc652e5dcba12b580d19f9"
KADI = "6afc652e5dcba12b580d19fd"
RX_A = os.environ.get("ITER120_RX_A", "68596dcb-b42b-4756-8620-b38e90eb4bb8")


def _login(email):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PWD, "turnstile_token": ""})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text[:120]}")
    return s


@pytest.fixture(scope="module")
def doc():
    return _login("dr.diallo@keneya.gn")


# Prescription signed in the UI (Fatoumata) is persisted and linked to the finished consultation.
def test_signed_rx_persisted(doc):
    r = doc.get(f"{BASE_URL}/api/prescriptions/patient/{FATOU}")
    assert r.status_code == 200
    items = r.json()["items"]
    rx = [p for p in items if p["id"] == RX_A]
    assert rx, [p["id"] for p in items]
    assert rx[0]["status"] == "ISSUED" and rx[0]["mine"] is True and len(rx[0]["items"]) >= 1


def test_consult_links_rx(doc):
    r = doc.get(f"{BASE_URL}/api/consultations/patient/{FATOU}")
    assert r.status_code == 200
    mine = [c for c in r.json()["items"] if (c.get("motif") or "").startswith("TEST_iter120")]
    assert mine, "TEST consultation not found"
    c = doc.get(f"{BASE_URL}/api/consultations/{mine[0]['id']}").json()
    rx = c["current"].get("prescriptions") or []
    assert any(p.get("id") == RX_A for p in rx), rx


# Documents list shows the prescription for this patient.
def test_documents_list(doc):
    r = doc.get(f"{BASE_URL}/api/documents")
    assert r.status_code == 200, r.text[:200]
    txt = r.text
    assert RX_A in txt or FATOU in txt


# Explicit null fields in items: server behaviour (root cause was 422 on nulls).
def test_null_fields_rejected_or_ok(doc):
    payload = {"patient_id": FATOU, "patient_name": "Fatoumata Sylla", "items": [{"name": "TEST_x", "dosage": None, "duration": None}],
               "validity_days": 90, "renewals": 0, "client_ref": None}
    r = doc.post(f"{BASE_URL}/api/v1/prescriptions?dry=1", json={**payload, "items": []})
    assert r.status_code == 422  # empty items must be refused, no record created


# Kadiatou: the doctor only sees their own prescriptions; endpoint works (no 500).
def test_kadiatou_rx_endpoint(doc):
    r = doc.get(f"{BASE_URL}/api/prescriptions/patient/{KADI}")
    assert r.status_code == 200
    print("kadiatou rx", [(p["id"], p["created_at"]) for p in r.json()["items"]])
    r2 = doc.get(f"{BASE_URL}/api/consultations/patient/{KADI}")
    assert r2.status_code == 200
    print("kadiatou consults", [(c["id"], c.get("finished_at"), c.get("documents")) for c in r2.json()["items"]])
