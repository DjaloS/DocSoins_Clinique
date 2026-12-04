"""Focused regression for asynchronous Mobile Money simulation after request completion."""
import os
import time
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")


def test_push_ussd_reaches_terminal_state_after_simulation_delay():
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    login = session.post(f"{BASE_URL}/api/auth/login", json={"email": "secretariat@keneya.gn", "password": "Passer123!"}, timeout=15)
    assert login.status_code == 200
    doctors = session.get(f"{BASE_URL}/api/doctors", params={"limit": 1}, timeout=15).json()["items"]
    push = session.post(f"{BASE_URL}/api/billing/push-ussd", json={"doctor_id": doctors[0]["id"], "amount_gnf": 1111, "method": "MTN_MOMO", "phone": "+224620099995", "patient_name": "TEST_r2 async"}, timeout=15)
    assert push.status_code == 200
    invoice_id = push.json()["id"]
    assert push.json()["status"] == "PENDING"
    time.sleep(8)
    result = session.get(f"{BASE_URL}/api/billing/invoices/{invoice_id}", timeout=15)
    assert result.status_code == 200
    assert result.json()["status"] in {"SUCCESSFUL", "FAILED"}
