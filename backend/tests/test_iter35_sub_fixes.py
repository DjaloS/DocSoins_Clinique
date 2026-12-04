# Iteration 35: retest of subscription fixes (idempotent/concurrent confirm, simulation env flag, secretary /me any-active)
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/backend/.env')
load_dotenv('/app/frontend/.env')
sys.path.insert(0, '/app/backend')
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]

DOCTOR_EMAIL = "dr.diallo@keneya.gn"
SECRETARY_EMAIL = "secretariat@keneya.gn"
PATIENT_EMAIL = "patient@keneya.gn"
MFA_FIELDS = {"mfa_enabled": "", "mfa_secret": "", "mfa_secret_pending": "", "mfa_last_counter": ""}


def _user(email):
    return db.users.find_one({"email": email})


def _hdr(u):
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module", autouse=True)
def setup_cleanup():
    doc, sec = _user(DOCTOR_EMAIL), _user(SECRETARY_EMAIL)
    pre_subs = [x["user_id"] for x in db.subscriptions.find({}, {"user_id": 1})]
    pre_pays = [x["reference"] for x in db.subscription_payments.find({}, {"reference": 1})]
    db.users.update_many({"_id": {"$in": [doc["_id"], sec["_id"]]}}, {"$set": {"mfa_enabled": True}})
    db.subscriptions.delete_many({"user_id": str(doc["_id"])})
    yield
    db.users.update_many({"_id": {"$in": [doc["_id"], sec["_id"]]}}, {"$unset": MFA_FIELDS})
    db.subscriptions.delete_many({"user_id": {"$nin": pre_subs}})
    db.subscriptions.delete_many({"user_id": str(doc["_id"])})
    db.subscription_payments.delete_many({"reference": {"$nin": pre_pays}})
    test_ids = [u["_id"] for u in db.users.find({"email": {"$regex": "^test_iter35"}})]
    db.doctors.delete_many({"user_id": {"$in": [str(i) for i in test_ids]}})
    db.subscriptions.delete_many({"user_id": {"$in": [str(i) for i in test_ids]}})
    db.users.delete_many({"_id": {"$in": test_ids}})


class TestConfirmIdempotent:
    def test_double_confirm_extends_once(self):
        h = _hdr(_user(DOCTOR_EMAIL))
        uid = str(_user(DOCTOR_EMAIL)["_id"])
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/renew", headers=h, json={"plan_name": "INDEPENDANT"})
        assert r.status_code == 200, r.text
        assert r.json()["simulated"] is True
        ref = r.json()["reference"]
        r1 = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{ref}", headers=h)
        r2 = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{ref}", headers=h)
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.json()["subscription"]["expires_at"] == r2.json()["subscription"]["expires_at"]
        exp = datetime.fromisoformat(db.subscriptions.find_one({"user_id": uid})["expires_at"])
        days = (exp - datetime.now(timezone.utc)).total_seconds() / 86400
        assert 29.9 < days <= 30.01, days

    def test_concurrent_confirm_extends_once(self):
        h = _hdr(_user(DOCTOR_EMAIL))
        uid = str(_user(DOCTOR_EMAIL)["_id"])
        before = datetime.fromisoformat(db.subscriptions.find_one({"user_id": uid})["expires_at"])
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/renew", headers=h, json={"plan_name": "CABINET"})
        ref = r.json()["reference"]
        with ThreadPoolExecutor(max_workers=6) as ex:
            res = list(ex.map(lambda _: requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{ref}", headers=h), range(6)))
        assert all(x.status_code == 200 for x in res), [x.text for x in res]
        after = datetime.fromisoformat(db.subscriptions.find_one({"user_id": uid})["expires_at"])
        delta = (after - before).total_seconds() / 86400
        # active sub -> stacked from current expiry: exactly +30 days once (not +60/+180)
        assert 29.99 < delta < 30.01, delta
        s = db.subscriptions.find_one({"user_id": uid})
        assert s["plan_name"] == "CABINET" and s["status"] == "ACTIVE"


class TestSimulationFlag:
    def test_env_flag_true(self):
        assert os.environ.get("SUBSCRIPTION_SIMULATION") == "true"

    def test_confirm_pending_non_simulated_409(self):
        u = _user(DOCTOR_EMAIL)
        ref = f"SUB-TESTITER35{int(time.time())}"
        db.subscription_payments.insert_one({"reference": ref, "user_id": str(u["_id"]), "plan_name": "CABINET",
                                             "amount_gnf": 250000, "status": "PENDING", "provider": "DJOMY"})
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{ref}", headers=_hdr(u))
        assert r.status_code == 409


class TestSecretaryMe:
    def test_secretary_sees_active_if_any_doctor_active(self):
        sec = _user(SECRETARY_EMAIL)
        doc = _user(DOCTOR_EMAIL)
        clinic = sec.get("clinic_id")
        assert clinic, "secretary has no clinic_id"
        # create a TEST doctor in same clinic with EXPIRED subscription inserted FIRST in doctors order
        email = f"test_iter35_doc_{int(time.time())}@example.com"
        tid = str(db.users.insert_one({"email": email, "name": "TEST Doc", "role": "doctor", "token_version": 0, "mfa_enabled": True}).inserted_id)
        db.doctors.insert_one({"user_id": tid, "clinic_id": clinic, "name": "TEST Doc"})
        db.subscriptions.insert_one({"user_id": tid, "plan_name": "INDEPENDANT", "status": "EXPIRED", "price_gnf": 100000,
                                     "expires_at": (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()})
        # move TEST doc to front: reorder by checking owner ordering is not relied upon; also expire dr.diallo case below
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=_hdr(sec))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["can_pay"] is False
        assert d["subscription"]["active"] is True and d["subscription"]["status"] == "ACTIVE", d
        assert requests.get(f"{BASE_URL}/api/billing/journal", headers=_hdr(sec)).status_code not in (402, 403)
        # now expire dr.diallo: secretary should see inactive + 402
        db.subscriptions.update_one({"user_id": str(doc["_id"])}, {"$set": {"expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
        d = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=_hdr(sec)).json()
        assert d["subscription"]["active"] is False
        assert requests.get(f"{BASE_URL}/api/billing/journal", headers=_hdr(sec)).status_code == 402
        # expired TEST doctor reactivated -> secretary active again even though dr.diallo expired
        db.subscriptions.update_one({"user_id": tid}, {"$set": {"status": "ACTIVE", "expires_at": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()}})
        d = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=_hdr(sec)).json()
        assert d["subscription"]["active"] is True and d["subscription"]["plan_name"] == "INDEPENDANT", d


class TestRegression:
    def test_patient_ok(self):
        h = _hdr(_user(PATIENT_EMAIL))
        assert requests.get(f"{BASE_URL}/api/appointments/mine", headers=h).status_code == 200
        assert requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=h).status_code == 403

    def test_admin_never_402(self):
        email = f"test_iter35_admin_{int(time.time())}@example.com"
        res = db.users.insert_one({"email": email, "name": "TEST Admin", "role": "admin", "token_version": 0, "mfa_enabled": True})
        db.admin_users.insert_one({"user_id": str(res.inserted_id), "email": email, "id": str(res.inserted_id), "is_active": True, "role": "ADMIN_STAFF"})
        try:
            r = requests.get(f"{BASE_URL}/api/admin/settings", headers=_hdr(_user(email)))
            assert r.status_code == 200, r.text
        finally:
            db.admin_users.delete_many({"user_id": str(res.inserted_id)})
