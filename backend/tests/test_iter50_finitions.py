# Iteration 50: offline subscription payment (renew 503), plans online_payment flag, admin manual activation + receipt email, secretariat dates
import asyncio
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta

import pytest
import requests

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DIALLO = "6ac4fd4be5d11ff0620d33e0"
MSG = "Paiement par Orange Money ou en espèces auprès de DocSoins : contactez-nous"


@pytest.fixture(scope="module")
def tokens():
    out = subprocess.check_output([sys.executable, "/app/backend/tests/shot_cookies.py"], cwd="/app/backend")
    return json.loads(out.decode().strip().splitlines()[-1])


def sess(tokens, role):
    s = requests.Session()
    s.cookies.set("access_token", tokens[role]["access_token"])
    return s


def run(x):
    return x


def dbq():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


# Subscriptions: plans + renew offline
class TestOfflineSubscription:
    def test_plans_online_payment_false(self, tokens):
        r = sess(tokens, "doctor").get(f"{BASE_URL}/api/v1/subscriptions/plans")
        assert r.status_code == 200
        d = r.json()
        assert d["online_payment"] is False
        assert len(d["items"]) >= 3

    def test_renew_returns_503_contact(self, tokens):
        r = sess(tokens, "doctor").post(f"{BASE_URL}/api/v1/subscriptions/renew", json={"plan_name": "CABINET"})
        assert r.status_code == 503, r.text
        assert MSG in r.json()["detail"]


# Admin manual activation
class TestManualActivation:
    created_refs = []

    def test_requires_admin(self, tokens):
        r = sess(tokens, "doctor").post(f"{BASE_URL}/api/v1/admin/subscriptions/manual",
                                        json={"doctor_user_id": DIALLO, "plan_name": "CABINET", "months": 1, "amount_gnf": 1, "method": "CASH"})
        assert r.status_code == 403

    def test_invalid_doctor_404_and_validation(self, tokens):
        s = sess(tokens, "admin")
        r = s.post(f"{BASE_URL}/api/v1/admin/subscriptions/manual",
                   json={"doctor_user_id": "000000000000000000000000", "plan_name": "CABINET", "months": 1, "amount_gnf": 1, "method": "CASH"})
        assert r.status_code == 404
        r = s.post(f"{BASE_URL}/api/v1/admin/subscriptions/manual",
                   json={"doctor_user_id": DIALLO, "plan_name": "FOO", "months": 1, "amount_gnf": 1, "method": "CASH"})
        assert r.status_code == 422
        r = s.post(f"{BASE_URL}/api/v1/admin/subscriptions/manual",
                   json={"doctor_user_id": DIALLO, "plan_name": "CABINET", "months": 13, "amount_gnf": 1, "method": "CASH"})
        assert r.status_code == 422

    def test_manual_extends_30_days_and_emails(self, tokens):
        db = dbq()
        before = run(db.subscriptions.find_one({"user_id": DIALLO}))
        s = sess(tokens, "admin")
        r = s.post(f"{BASE_URL}/api/v1/admin/subscriptions/manual",
                   json={"doctor_user_id": DIALLO, "plan_name": "CABINET", "months": 1, "amount_gnf": 250000, "method": "CASH", "note": "TEST_iter50"})
        assert r.status_code == 200, r.text
        d = r.json()
        TestManualActivation.created_refs.append(d["reference"])
        assert d["reference"].startswith("REC-")
        assert "_id" not in d
        assert d["provider"] == "MANUAL" and d["method"] == "CASH" and d["amount_gnf"] == 250000
        after = run(db.subscriptions.find_one({"user_id": DIALLO}))
        delta = datetime.fromisoformat(after["expires_at"]) - datetime.fromisoformat(before["expires_at"])
        assert delta == timedelta(days=30), delta
        assert after["status"] == "ACTIVE" and after["plan_name"] == "CABINET"
        log = run(db.email_log.find_one({"kind": "receipt"}, sort=[("_id", -1)]))
        assert log is not None
        print("email_status", d.get("email_status"), log.get("status"))
        h = s.get(f"{BASE_URL}/api/v1/admin/subscriptions/manual").json()["items"]
        assert any(i["reference"] == d["reference"] for i in h)


@pytest.fixture(scope="module", autouse=True)
def restore():
    yield
    db = dbq()
    run(db.subscriptions.update_one({"user_id": DIALLO}, {"$set": {"plan_name": "CABINET", "status": "ACTIVE", "expires_at": "2027-05-28T12:00:00+00:00", "price_gnf": 250000}}))
    for ref in TestManualActivation.created_refs:
        run(db.subscription_payments.delete_one({"reference": ref, "provider": "MANUAL"}))
