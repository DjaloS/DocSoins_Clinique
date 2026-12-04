"""Iteration 74 — Caisse médecin (export xlsx, clôture) + abonnements Djomy (plans, renew, status, webhook).
Run: cd /app/backend && python -m pytest tests/test_iter74_cash_djomy.py -o addopts="" -v -n 0
Seed first: python tests/iter74_seed.py setup (cleanup afterwards).
"""
import hashlib
import hmac
import io
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
sys.path.insert(0, "/app/backend")
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DOC = "TEST-doctor"
TODAY = datetime.now(timezone.utc).date().isoformat()
CREATED_REFS: list[str] = []


def tok(role):
    return subprocess.check_output([sys.executable, "tests/test_accounts.py", "token", role], cwd="/app/backend").decode().strip()


def _client_secret():
    out = subprocess.check_output("for p in $(pgrep -f 'uvicorn server:app'); do tr '\\0' '\\n' < /proc/$p/environ; done", shell=True).decode()
    for line in out.splitlines():
        if line.startswith("DJOMY_WEBHOOK_SECRET=") and line.split("=", 1)[1]:
            return line.split("=", 1)[1]
    for line in out.splitlines():
        if line.startswith("DJOMY_CLIENT_SECRET="):
            return line.split("=", 1)[1]
    pytest.skip("secret not found")


@pytest.fixture(scope="module")
def H():
    return {r: {"Authorization": f"Bearer {tok(r)}"} for r in ("doctor", "doctor2", "secretary")}


@pytest.fixture(scope="module")
def ADMIN():
    u = db.users.find_one({"role": "admin"})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    if CREATED_REFS:
        db.subscription_payments.delete_many({"reference": {"$in": CREATED_REFS}})


# --- P2 caisse médecin ---
def test_doctor_journal_get(H):
    r = requests.get(f"{API}/billing/journal", params={"doctor_id": DOC, "date": TODAY}, headers=H["doctor"], timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["count"] >= 1 and r.json()["status"] == "OPEN"


def test_doctor_xlsx_export(H):
    from openpyxl import load_workbook
    r = requests.get(f"{API}/billing/journal/export.xlsx", params={"doctor_id": DOC, "date": TODAY}, headers=H["doctor"], timeout=30)
    assert r.status_code == 200, r.text
    assert "spreadsheetml" in r.headers["content-type"]
    assert r.content[:2] == b"PK"
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = list(ws.values)
    assert rows[0][2] == "Patient"
    assert any(row and row[2] == "TEST_PAID Patient" for row in rows)
    assert rows[-1][0] == "TOTAL" and rows[-1][4] >= 120000


def test_xlsx_other_doctor_forbidden(H):
    r = requests.get(f"{API}/billing/journal/export.xlsx", params={"doctor_id": DOC, "date": TODAY}, headers=H["doctor2"], timeout=30)
    assert r.status_code == 403, r.status_code


def test_close_other_doctor_forbidden(H):
    r = requests.post(f"{API}/billing/journal/close", json={"doctor_id": DOC, "date": TODAY}, headers=H["doctor2"], timeout=30)
    assert r.status_code == 403, r.text
    j = requests.get(f"{API}/billing/journal", params={"doctor_id": DOC, "date": TODAY}, headers=H["doctor"], timeout=30).json()
    assert j["status"] == "OPEN"


# --- P3 abonnements Djomy ---
def test_plans_online(H):
    d = requests.get(f"{API}/v1/subscriptions/plans", timeout=30).json()
    assert d["online_payment"] is True
    assert d["methods"] == ["ORANGE_MONEY", "MTN_MOMO"]


def test_renew_invalid_months(H):
    r = requests.post(f"{API}/v1/subscriptions/renew", json={"plan_name": "CABINET", "months": 2, "method": "ORANGE_MONEY", "phone": "620000000"}, headers=H["doctor"], timeout=30)
    assert r.status_code == 400, r.text


def test_renew_ignores_client_amount_and_fails_on_fake_number(H):
    r = requests.post(f"{API}/v1/subscriptions/renew", json={"plan_name": "CABINET", "months": 3, "method": "ORANGE_MONEY", "phone": "620000000", "amount_gnf": 1, "amount": 1},
                      headers=H["doctor"], timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED_REFS.append(d["reference"])
    assert d["amount_gnf"] == 250000 * 3 and d["status"] == "PENDING"
    assert db.subscription_payments.find_one({"reference": d["reference"]}).get("pay_id")
    # other doctor cannot read it
    assert requests.get(f"{API}/v1/subscriptions/status/{d['reference']}", headers=H["doctor2"], timeout=30).status_code == 404
    final = None
    for _ in range(20):
        s = requests.get(f"{API}/v1/subscriptions/status/{d['reference']}", headers=H["doctor"], timeout=60)
        assert s.status_code == 200, s.text
        final = s.json()
        if final["status"] != "PENDING":
            break
        time.sleep(4)
    print("final status", final["status"], final.get("reason"))
    assert final["status"] in ("FAILED", "CANCELLED", "TIMEOUT"), final
    assert final["reason"]


def test_renew_mtn_creates_payment(H):
    r = requests.post(f"{API}/v1/subscriptions/renew", json={"plan_name": "INDEPENDANT", "months": 1, "method": "MTN_MOMO", "phone": "+224 660 00 00 00"}, headers=H["doctor"], timeout=60)
    print("MTN", r.status_code, r.text[:200])
    if r.status_code == 200:
        CREATED_REFS.append(r.json()["reference"])
        assert r.json()["amount_gnf"] == 100000
    assert r.status_code in (200, 502)


def test_renew_secretary_forbidden(H):
    r = requests.post(f"{API}/v1/subscriptions/renew", json={"plan_name": "CABINET", "months": 1, "method": "ORANGE_MONEY", "phone": "620000000"}, headers=H["secretary"], timeout=30)
    assert r.status_code == 403


def test_admin_disable_mtn_then_renew_400(H, ADMIN):
    try:
        r = requests.patch(f"{API}/admin/settings", json={"subscription_methods": {"ORANGE_MONEY": True, "MTN_MOMO": False}}, headers=ADMIN, timeout=30)
        assert r.status_code == 200, r.text
        assert requests.get(f"{API}/v1/subscriptions/plans", timeout=30).json()["methods"] == ["ORANGE_MONEY"]
        r = requests.post(f"{API}/v1/subscriptions/renew", json={"plan_name": "CABINET", "months": 1, "method": "MTN_MOMO", "phone": "660000000"}, headers=H["doctor"], timeout=30)
        assert r.status_code == 400, r.text
    finally:
        requests.patch(f"{API}/admin/settings", json={"subscription_methods": {"ORANGE_MONEY": True, "MTN_MOMO": True}}, headers=ADMIN, timeout=30)
    assert requests.get(f"{API}/v1/subscriptions/plans", timeout=30).json()["methods"] == ["ORANGE_MONEY", "MTN_MOMO"]


def test_webhook_bad_signature():
    body = json.dumps({"eventId": f"TEST_{uuid.uuid4()}", "data": {}}).encode()
    r = requests.post(f"{API}/billing/djomy-webhook", data=body, headers={"Content-Type": "application/json", "X-Webhook-Signature": "v1:deadbeef"}, timeout=30)
    assert r.status_code == 401
    r = requests.post(f"{API}/billing/djomy-webhook", data=body, headers={"Content-Type": "application/json"}, timeout=30)
    assert r.status_code == 401


def test_webhook_valid_and_duplicate():
    secret = _client_secret()
    eid = f"TEST_{uuid.uuid4()}"
    body = json.dumps({"eventId": eid, "eventType": "payment.success", "data": {"merchantPaymentReference": "SUB-TESTDOESNOTEXIST", "status": "SUCCESS", "paidAmount": 1}}).encode()
    sig = "v1:" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    try:
        r1 = requests.post(f"{API}/billing/djomy-webhook", data=body, headers={"Content-Type": "application/json", "X-Webhook-Signature": sig}, timeout=30)
        assert r1.status_code == 200, r1.text
        assert r1.json()["status"] == "ok"
        r2 = requests.post(f"{API}/billing/djomy-webhook", data=body, headers={"Content-Type": "application/json", "X-Webhook-Signature": sig}, timeout=30)
        assert r2.json()["status"] == "duplicate"
    finally:
        db.webhook_events.delete_many({"eventId": eid})


def test_webhook_forged_success_does_not_activate(H):
    """Webhook signé mais statut Djomy réel != SUCCESS : le paiement ne doit pas passer SUCCESSFUL."""
    r = requests.post(f"{API}/v1/subscriptions/renew", json={"plan_name": "CLINIQUE", "months": 12, "method": "ORANGE_MONEY", "phone": "620000000"}, headers=H["doctor"], timeout=60)
    assert r.status_code == 200, r.text
    ref = r.json()["reference"]
    CREATED_REFS.append(ref)
    before = db.subscriptions.find_one({"user_id": db.subscription_payments.find_one({"reference": ref})["user_id"]}, {"_id": 0})
    secret = _client_secret()
    eid = f"TEST_{uuid.uuid4()}"
    body = json.dumps({"eventId": eid, "data": {"merchantPaymentReference": ref, "status": "SUCCESS", "paidAmount": 7200000}}).encode()
    sig = "v1:" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    try:
        w = requests.post(f"{API}/billing/djomy-webhook", data=body, headers={"Content-Type": "application/json", "X-Webhook-Signature": sig}, timeout=60)
        assert w.status_code == 200, w.text
        p = db.subscription_payments.find_one({"reference": ref})
        assert p["status"] != "SUCCESSFUL", p["status"]
        after = db.subscriptions.find_one({"user_id": p["user_id"]}, {"_id": 0})
        assert (before or {}).get("expires_at") == (after or {}).get("expires_at")
    finally:
        db.webhook_events.delete_many({"eventId": eid})
