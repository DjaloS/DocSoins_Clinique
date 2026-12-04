# Iteration 34: Mandatory TOTP MFA for professionals + SaaS subscription lock (402) + simulated Djomy renewal
import hashlib
import os
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone

import pyotp
import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/backend/.env')
load_dotenv('/app/frontend/.env')
sys.path.insert(0, '/app/backend')
from auth import create_access_token  # noqa: E402
from security import decrypt_data  # noqa: E402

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


def _next_code(secret):
    """Code for the next 30s window (accepted with +1 drift) to avoid replay of last counter."""
    return pyotp.TOTP(secret).at(datetime.now(timezone.utc) + timedelta(seconds=30))


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    doc, sec = _user(DOCTOR_EMAIL), _user(SECRETARY_EMAIL)
    db.users.update_many({"_id": {"$in": [doc["_id"], sec["_id"]]}}, {"$unset": MFA_FIELDS})
    db.subscriptions.delete_many({"user_id": str(doc["_id"])})
    pre_subs = [x["user_id"] for x in db.subscriptions.find({}, {"user_id": 1})]
    yield
    db.subscriptions.delete_many({"user_id": {"$nin": pre_subs}})
    db.users.update_many({"_id": {"$in": [doc["_id"], sec["_id"]]}}, {"$unset": MFA_FIELDS})
    db.subscriptions.delete_many({"user_id": str(doc["_id"])})
    db.subscription_payments.delete_many({"user_id": {"$in": [str(doc["_id"])]}})
    test_ids = [u["_id"] for u in db.users.find({"email": {"$regex": "^test_iter34"}})]
    db.admin_users.delete_many({"user_id": {"$in": [str(i) for i in test_ids]}})
    db.subscription_payments.delete_many({"user_id": {"$in": [str(i) for i in test_ids]}})
    db.subscriptions.delete_many({"user_id": {"$in": [str(i) for i in test_ids]}})
    db.users.delete_many({"_id": {"$in": test_ids}})
    db.mfa_challenges.delete_many({"user_id": {"$in": [str(doc["_id"])] + [str(i) for i in test_ids]}})


# ---------- MFA ----------
class TestMfa:
    def test_doctor_without_mfa_blocked(self):
        r = requests.get(f"{BASE_URL}/api/appointments/doctor", headers=_hdr(_user(DOCTOR_EMAIL)))
        assert r.status_code == 403, r.text
        assert "Double authentification requise" in r.json()["detail"]

    def test_me_flags(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=_hdr(_user(DOCTOR_EMAIL)))
        assert r.status_code == 200 and r.json()["mfa_setup_required"] is True
        assert "mfa_secret" not in r.json() and "password_hash" not in r.json()
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=_hdr(_user(PATIENT_EMAIL)))
        assert r.status_code == 200 and r.json()["mfa_setup_required"] is False

    def test_patient_unaffected(self):
        r = requests.get(f"{BASE_URL}/api/appointments/mine", headers=_hdr(_user(PATIENT_EMAIL)))
        assert r.status_code == 200, r.text

    def test_patient_cannot_setup(self):
        r = requests.post(f"{BASE_URL}/api/auth/mfa/setup", headers=_hdr(_user(PATIENT_EMAIL)))
        assert r.status_code == 403

    def test_setup_confirm_replay(self):
        h = _hdr(_user(DOCTOR_EMAIL))
        r = requests.post(f"{BASE_URL}/api/auth/mfa/setup", headers=h)
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d["secret"]) >= 16 and "issuer=NimbaSoins" in d["otpauth_url"] and d["otpauth_url"].startswith("otpauth://totp/")
        stored = _user(DOCTOR_EMAIL)["mfa_secret_pending"]
        assert stored != d["secret"] and decrypt_data(stored) == d["secret"]  # encrypted at rest
        r = requests.post(f"{BASE_URL}/api/auth/mfa/confirm", headers=h, json={"code": "000000" if pyotp.TOTP(d["secret"]).now() != "000000" else "111111"})
        assert r.status_code == 400
        code = pyotp.TOTP(d["secret"]).now()
        r = requests.post(f"{BASE_URL}/api/auth/mfa/confirm", headers=h, json={"code": code})
        assert r.status_code == 200, r.text
        assert r.json()["mfa_enabled"] is True and r.json()["mfa_setup_required"] is False
        # replay on verify with same code must fail
        tok = secrets.token_urlsafe(32)
        db.mfa_challenges.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": str(_user(DOCTOR_EMAIL)["_id"]),
                                      "attempts": 0, "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()})
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": code})
        assert r.status_code == 401 and r.json()["detail"] == "Code incorrect"
        # setup again -> 409
        r = requests.post(f"{BASE_URL}/api/auth/mfa/setup", headers=h)
        assert r.status_code == 409

    def test_pro_route_after_mfa(self):
        r = requests.get(f"{BASE_URL}/api/appointments/doctor", headers=_hdr(_user(DOCTOR_EMAIL)))
        assert r.status_code == 200, r.text

    def test_verify_challenge_flow(self):
        u = _user(DOCTOR_EMAIL)
        secret = decrypt_data(u["mfa_secret"])
        tok = secrets.token_urlsafe(32)
        db.mfa_challenges.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": str(u["_id"]),
                                      "attempts": 0, "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()})
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": "123456" if _next_code(secret) != "123456" else "654321"})
        assert r.status_code == 401
        ch = db.mfa_challenges.find_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest()})
        assert ch["attempts"] >= 1
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": _next_code(secret)})
        assert r.status_code == 200, r.text
        assert r.json()["email"] == DOCTOR_EMAIL and "mfa_secret" not in r.json()
        assert "access_token" in r.cookies or "access_token" in r.headers.get("set-cookie", "")
        assert "httponly" in r.headers.get("set-cookie", "").lower()
        # challenge consumed
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": _next_code(secret)})
        assert r.status_code == 401 and "expirée" in r.json()["detail"]

    def test_verify_lockout_after_5(self):
        u = _user(DOCTOR_EMAIL)
        tok = secrets.token_urlsafe(32)
        db.mfa_challenges.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": str(u["_id"]),
                                      "attempts": 0, "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()})
        secret = decrypt_data(u["mfa_secret"])
        bad = "000001" if _next_code(secret) != "000001" else "000002"
        for _ in range(5):
            r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": bad})
            assert r.status_code == 401 and r.json()["detail"] == "Code incorrect"
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": bad})
        assert r.status_code == 401 and "Vérification expirée" in r.json()["detail"]

    def test_verify_expired_challenge(self):
        u = _user(DOCTOR_EMAIL)
        tok = secrets.token_urlsafe(32)
        db.mfa_challenges.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": str(u["_id"]),
                                      "attempts": 0, "expires_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()})
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": tok, "code": _next_code(decrypt_data(u["mfa_secret"]))})
        assert r.status_code == 401 and "Vérification expirée" in r.json()["detail"]

    def test_verify_invalid_payload(self):
        r = requests.post(f"{BASE_URL}/api/auth/mfa/verify", json={"mfa_token": "x" * 30, "code": "12ab"})
        assert r.status_code == 422


# ---------- Subscription ----------
class TestSubscription:
    def test_trial_autocreated(self):
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=_hdr(_user(DOCTOR_EMAIL)))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["can_pay"] is True
        s = d["subscription"]
        assert s["status"] == "TRIAL" and s["plan_name"] == "ESSAI" and s["active"] is True and 6 <= s["days_left"] <= 7

    def test_plans(self):
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/plans")
        assert r.status_code == 200
        prices = {p["id"]: p["price_gnf"] for p in r.json()["items"]}
        assert prices == {"INDEPENDANT": 100000, "CABINET": 250000, "CLINIQUE": 600000}

    def test_expired_blocks_doctor(self):
        uid = str(_user(DOCTOR_EMAIL)["_id"])
        db.subscriptions.update_one({"user_id": uid}, {"$set": {"expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
        h = _hdr(_user(DOCTOR_EMAIL))
        r = requests.get(f"{BASE_URL}/api/appointments/doctor", headers=h)
        assert r.status_code == 402, r.text
        assert "expiré" in r.json()["detail"]
        assert db.subscriptions.find_one({"user_id": uid})["status"] == "EXPIRED"
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=h)
        assert r.status_code == 200 and r.json()["subscription"]["active"] is False and r.json()["subscription"]["status"] == "EXPIRED"
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=h).status_code == 200

    def test_secretary_blocked_and_cannot_pay(self):
        sec = _user(SECRETARY_EMAIL)
        # enable MFA directly (fake secret) to reach subscription layer
        db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": True}})
        h = _hdr(_user(SECRETARY_EMAIL))
        r = requests.get(f"{BASE_URL}/api/billing/journal", headers=h)
        assert r.status_code == 402, r.text
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=h)
        assert r.status_code == 200 and r.json()["can_pay"] is False and r.json()["subscription"]["status"] == "EXPIRED"
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/renew", headers=h, json={"plan_name": "CABINET"})
        assert r.status_code == 403

    def test_invalid_plan(self):
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/renew", headers=_hdr(_user(DOCTOR_EMAIL)), json={"plan_name": "GOLD"})
        assert r.status_code == 422

    def test_renew_confirm_flow(self):
        h = _hdr(_user(DOCTOR_EMAIL))
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/renew", headers=h, json={"plan_name": "CABINET"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["simulated"] is True and "/forfaits?ref=SUB-" in d["paymentUrl"] and d["reference"].startswith("SUB-")
        pay = db.subscription_payments.find_one({"reference": d["reference"]})
        assert pay["status"] == "PENDING" and pay["amount_gnf"] == 250000
        # still locked before confirm
        assert requests.get(f"{BASE_URL}/api/appointments/doctor", headers=h).status_code == 402
        r = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{d['reference']}", headers=h)
        assert r.status_code == 200, r.text
        s = r.json()["subscription"]
        assert s["status"] == "ACTIVE" and s["plan_name"] == "CABINET" and s["price_gnf"] == 250000 and 29 <= s["days_left"] <= 30
        assert db.subscription_payments.find_one({"reference": d["reference"]})["status"] == "SUCCESSFUL"
        # idempotent confirm
        r2 = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{d['reference']}", headers=h)
        assert r2.status_code == 200 and r2.json()["subscription"]["expires_at"] == s["expires_at"]
        assert requests.get(f"{BASE_URL}/api/appointments/doctor", headers=h).status_code == 200
        # secretary unlocked too
        TestSubscription.ref = d["reference"]
        rs = requests.get(f"{BASE_URL}/api/billing/journal", headers=_hdr(_user(SECRETARY_EMAIL)))
        assert rs.status_code not in (401, 402, 403), rs.text

    def test_confirm_other_doctor_ref_404(self):
        other = db.users.find_one({"role": "doctor", "email": {"$ne": DOCTOR_EMAIL}})
        assert other, "need second doctor"
        db.users.update_one({"_id": other["_id"]}, {"$set": {"mfa_enabled": True}})
        try:
            r = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/{TestSubscription.ref}", headers=_hdr(_user(other["email"])))
            assert r.status_code == 404
            r = requests.post(f"{BASE_URL}/api/v1/subscriptions/confirm/SUB-NOPE", headers=_hdr(_user(DOCTOR_EMAIL)))
            assert r.status_code == 404
        finally:
            if not other.get("mfa_enabled"):
                db.users.update_one({"_id": other["_id"]}, {"$unset": {"mfa_enabled": ""}})
            if not db.subscriptions.find_one({"user_id": str(other["_id"]), "created_at": {"$lt": "2000"}}):
                pass

    def test_admin_never_402(self):
        email = f"test_iter34_admin_{int(time.time())}@example.com"
        res = db.users.insert_one({"email": email, "name": "TEST Admin", "role": "admin", "token_version": 0, "mfa_enabled": True,
                                   "created_at": datetime.now(timezone.utc).isoformat()})
        db.admin_users.insert_one({"user_id": str(res.inserted_id), "email": email, "id": str(res.inserted_id), "is_active": True, "role": "ADMIN_STAFF"})
        r = requests.get(f"{BASE_URL}/api/admin/settings", headers=_hdr(_user(email)))
        assert r.status_code == 200, r.text
        # super admin without MFA gets 403 MFA (not 402)
        r = requests.get(f"{BASE_URL}/api/admin/settings", headers=_hdr(_user("souleymaned441@gmail.com")))
        assert r.status_code == 403 and "Double authentification" in r.json()["detail"]

    def test_secretary_no_clinic_402(self):
        email = f"test_iter34_sec_{int(time.time())}@example.com"
        db.users.insert_one({"email": email, "name": "TEST Sec", "role": "secretary", "token_version": 0, "mfa_enabled": True,
                             "created_at": datetime.now(timezone.utc).isoformat()})
        r = requests.get(f"{BASE_URL}/api/billing/journal", headers=_hdr(_user(email)))
        assert r.status_code == 402
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=_hdr(_user(email)))
        assert r.status_code == 200 and r.json() == {"subscription": None, "can_pay": False}

    def test_patient_subscriptions_me_forbidden(self):
        r = requests.get(f"{BASE_URL}/api/v1/subscriptions/me", headers=_hdr(_user(PATIENT_EMAIL)))
        assert r.status_code == 403
