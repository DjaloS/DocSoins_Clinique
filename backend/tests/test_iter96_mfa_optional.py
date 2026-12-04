# Iteration 96 : double authentification FACULTATIVE (patient/médecin/secrétaire), admin obligatoire, codes de secours,
# désactivation (mot de passe / code e-mail), snooze, réactivation après 2FA, Google + 2FA. Lancer avec -n 0.
import asyncio
import hashlib
import os
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pyotp
import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = f"{BASE_URL}/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = "TEST_Pass123!xyz"
LOOP = asyncio.new_event_loop()
S: dict = {"uids": []}

import auth  # noqa: E402
from fastapi import BackgroundTasks, Response  # noqa: E402


async def _ok(*a, **k):
    return None
auth.verify_turnstile = _ok


class Req:
    class client:
        host = "127.0.0.1"
    headers: dict = {}
    cookies: dict = {}
    url = None


def run(coro):
    return LOOP.run_until_complete(coro)


def bearer(uid):
    u = DB.users.find_one({"_id": ObjectId(uid)})
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + auth.create_access_token(uid, u["email"], u["role"], u.get("token_version", 0))
    return s


def mk_user(role, **extra):
    email = f"test_mfa_{role}_{uuid.uuid4().hex[:6]}@example.com"
    uid = str(DB.users.insert_one({"email": email, "name": f"TEST_MFA {role}", "role": role, "is_test": True, "account_status": "ACTIVE",
                                   "password_hash": auth.hash_password(PWD), "token_version": 0, "birth_date": "1990-01-01",
                                   "created_at": datetime.now(timezone.utc).isoformat(), **extra}).inserted_id)
    S["uids"].append(uid)
    return uid, email


def inproc_login(email):
    return run(auth.login(auth.LoginIn(email=email, password=PWD, turnstile_token="x"), Req(), Response()))


def totp_now(secret, offset=0):
    return pyotp.TOTP(secret).at(datetime.now(timezone.utc) + timedelta(seconds=offset))


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for uid in S["uids"]:
        DB.users.delete_one({"_id": ObjectId(uid)})
        DB.trusted_devices.delete_many({"user_id": uid})
        DB.mfa_challenges.delete_many({"user_id": uid})
    # comptes TEST- recréés par tests/test_accounts.py setup
    emails = ["test-medecin@docsoins.test", "test-medecin2@docsoins.test", "test-secretaire@docsoins.test", "test-patient@docsoins.test"]
    uids = [str(u["_id"]) for u in DB.users.find({"email": {"$in": emails}, "is_test": True}, {"_id": 1})]
    DB.doctors.delete_many({"id": {"$in": ["TEST-doctor", "TEST-doctor2"]}})
    DB.subscriptions.delete_many({"doctor_user_id": {"$in": uids}, "is_test": True})
    DB.secretariat_options.delete_many({"owner_id": {"$in": uids}})
    DB.users.delete_many({"email": {"$in": emails}, "is_test": True})


# --- Inscription patient : pas de 2FA
def test_register_patient_no_mfa():
    email = f"test_mfa_reg_{uuid.uuid4().hex[:6]}@example.com"
    out = run(auth.register(auth.RegisterIn(email=email, password=PWD, name="TEST_MFA Reg", birth_date="1990-01-01"), Req(), Response(), BackgroundTasks()))
    S["uids"].append(out["id"])
    assert out.get("mfa_enabled") in (False, None) and out["mfa_setup_required"] is False
    me = bearer(out["id"]).get(f"{API}/auth/me").json()
    assert not me.get("mfa_enabled") and me["mfa_setup_required"] is False
    r = bearer(out["id"]).get(f"{API}/appointments/mine")
    assert r.status_code == 200, r.text
    # Login sans 2FA => session directe
    res = inproc_login(email)
    assert "mfa_required" not in res and res["email"] == email


# --- Médecin TEST sans 2FA : routes protégées OK
def test_doctor_without_mfa_access():
    import subprocess
    subprocess.run(["python", "tests/test_accounts.py", "setup"], cwd="/app/backend", capture_output=True, check=True)
    u = DB.users.find_one({"email": "test-medecin@docsoins.test"})
    S["doc_mfa_before"] = u.get("mfa_enabled")
    DB.users.update_one({"_id": u["_id"]}, {"$set": {"mfa_enabled": False}, "$unset": {"mfa_secret": "", "mfa_nudge_until": ""}})
    s = bearer(str(u["_id"]))
    me = s.get(f"{API}/auth/me").json()
    assert me["mfa_enabled"] is False and me["mfa_setup_required"] is False
    r = s.get(f"{API}/doctors/me")
    assert r.status_code == 200, r.text
    sec = DB.users.find_one({"email": "test-secretaire@docsoins.test"})
    DB.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": False}})
    r = bearer(str(sec["_id"])).get(f"{API}/auth/me")
    assert r.status_code == 200 and r.json()["mfa_setup_required"] is False
    # Snooze
    r = s.post(f"{API}/auth/mfa/snooze")
    assert r.status_code == 200
    assert r.json()["mfa_nudge_until"] > (datetime.now(timezone.utc) + timedelta(days=29)).isoformat()
    assert s.get(f"{API}/auth/me").json().get("mfa_nudge_until") == r.json()["mfa_nudge_until"]
    DB.users.update_one({"_id": u["_id"]}, {"$unset": {"mfa_nudge_until": ""}})


# --- Activation patient + login TOTP + codes de secours à usage unique
def test_patient_enable_and_backup_codes():
    uid, email = mk_user("patient")
    s = bearer(uid)
    r = s.post(f"{API}/auth/mfa/setup")
    assert r.status_code == 200, r.text
    secret = r.json()["secret"]
    assert r.json()["otpauth_url"].startswith("otpauth://totp/")
    assert s.post(f"{API}/auth/mfa/confirm", json={"code": "000000" if totp_now(secret) != "000000" else "111111"}).status_code == 400
    r = s.post(f"{API}/auth/mfa/confirm", json={"code": totp_now(secret)})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["mfa_enabled"] is True and len(d["backup_codes"]) == 10
    assert all(re.fullmatch(r"[a-f0-9]{5}-[a-f0-9]{5}", c) for c in d["backup_codes"])
    assert s.post(f"{API}/auth/mfa/setup").status_code == 409
    S["p_uid"], S["p_email"], S["p_secret"], S["p_codes"] = uid, email, secret, d["backup_codes"]
    # Login => challenge
    ch = inproc_login(email)
    assert ch["mfa_required"] is True and len(ch["mfa_token"]) > 20
    # TOTP (code suivant, le compteur courant a été consommé à la confirmation)
    DB.users.update_one({"_id": ObjectId(uid)}, {"$unset": {"mfa_last_counter": ""}})
    r = requests.post(f"{API}/auth/mfa/verify", json={"code": totp_now(secret), "mfa_token": ch["mfa_token"]})
    assert r.status_code == 200 and r.json()["email"] == email, r.text
    # Code de secours : OK une fois, puis refusé
    code = d["backup_codes"][0]
    ch = inproc_login(email)
    r = requests.post(f"{API}/auth/mfa/verify", json={"code": code.upper(), "mfa_token": ch["mfa_token"]})
    S["upper_backup_status"] = r.status_code
    # iter97 : code de secours en MAJUSCULES accepté (et consommé)
    assert r.status_code == 200, r.text
    ch = inproc_login(email)
    r = requests.post(f"{API}/auth/mfa/verify", json={"code": code, "mfa_token": ch["mfa_token"]})
    assert r.status_code == 401
    assert len(DB.users.find_one({"_id": ObjectId(uid)})["mfa_backup_codes"]) == 9
    print("uppercase backup code status:", S["upper_backup_status"])


# --- Désactivation par mot de passe
def test_disable_with_password():
    uid, s = S["p_uid"], bearer(S["p_uid"])
    DB.trusted_devices.insert_one({"user_id": uid, "token_hash": "TEST_x", "expires_at": "2099-01-01"})
    assert s.post(f"{API}/auth/mfa/disable", json={"password": "wrong"}).status_code == 401
    assert s.post(f"{API}/auth/mfa/disable", json={}).status_code == 400
    r = s.post(f"{API}/auth/mfa/disable", json={"password": PWD})
    assert r.status_code == 200 and r.json()["mfa_enabled"] is False, r.text
    u = DB.users.find_one({"_id": ObjectId(uid)})
    assert not u.get("mfa_secret") and not u.get("mfa_backup_codes")
    assert DB.trusted_devices.count_documents({"user_id": uid}) == 0
    assert "mfa_required" not in inproc_login(S["p_email"])
    assert s.post(f"{API}/auth/mfa/disable", json={"password": PWD}).status_code == 409


# --- Désactivation par code e-mail (+ cooldown 60 s) pour un médecin
def test_disable_with_email_code_doctor():
    uid, email = mk_user("doctor")
    s = bearer(uid)
    secret = s.post(f"{API}/auth/mfa/setup").json()["secret"]
    assert s.post(f"{API}/auth/mfa/confirm", json={"code": totp_now(secret)}).status_code == 200
    r = s.post(f"{API}/auth/mfa/disable-code")
    assert r.status_code == 200 and r.json()["sent_to"] == email, r.text
    assert s.post(f"{API}/auth/mfa/disable-code").status_code == 429
    DB.users.update_one({"_id": ObjectId(uid)}, {"$set": {"mfa_disable_code.hash": hashlib.sha256(b"123456").hexdigest()}})
    assert s.post(f"{API}/auth/mfa/disable", json={"email_code": "654321"}).status_code == 400
    r = s.post(f"{API}/auth/mfa/disable", json={"email_code": "123456"})
    assert r.status_code == 200 and r.json()["mfa_enabled"] is False, r.text
    assert s.get(f"{API}/auth/me").json()["mfa_enabled"] is False


# --- Compte déjà activé garde la 2FA (secrétaire)
def test_existing_enabled_keeps_mfa():
    secret = pyotp.random_base32()
    uid, email = mk_user("secretary", mfa_enabled=True, mfa_secret=auth.encrypt_data(secret))
    ch = inproc_login(email)
    assert ch.get("mfa_required") is True


# --- Admin : 2FA obligatoire
def test_admin_mfa_mandatory():
    uid, email = mk_user("admin")
    DB.admin_users.insert_one({"user_id": uid, "is_active": True, "is_test": True, "role": "SUPER_ADMIN", "email": email})
    try:
        s = bearer(uid)
        me = s.get(f"{API}/auth/me")
        assert me.status_code == 200 and me.json()["mfa_setup_required"] is True
        r = s.get(f"{API}/admin/settings")
        r2 = s.get(f"{API}/doctors/me")
        print("admin protected:", r.status_code, r.text[:120], r2.status_code)
        assert 403 in (r.status_code, r2.status_code)
        assert "Double authentification requise" in (r.text + r2.text)
        # admin avec 2FA activée : désactivation interdite
        DB.users.update_one({"_id": ObjectId(uid)}, {"$set": {"mfa_enabled": True, "mfa_secret": auth.encrypt_data(pyotp.random_base32())}})
        assert s.post(f"{API}/auth/mfa/disable", json={"password": PWD}).status_code == 403
        assert s.post(f"{API}/auth/mfa/disable-code").status_code == 403
        assert DB.users.find_one({"_id": ObjectId(uid)})["mfa_enabled"] is True
    finally:
        DB.admin_users.delete_many({"user_id": uid})


# --- Réactivation après 2FA seulement
def test_reactivation_only_after_mfa():
    secret = pyotp.random_base32()
    uid, email = mk_user("patient", mfa_enabled=True, mfa_secret=auth.encrypt_data(secret), account_status="DELETION_PENDING",
                         deletion_requested_at=datetime.now(timezone.utc).isoformat(),
                         purge_on=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat())
    ch = inproc_login(email)
    assert ch.get("mfa_required") is True
    assert DB.users.find_one({"_id": ObjectId(uid)})["account_status"] == "DELETION_PENDING"
    r = requests.post(f"{API}/auth/mfa/verify", json={"code": "000001", "mfa_token": ch["mfa_token"]})
    assert r.status_code == 401
    assert DB.users.find_one({"_id": ObjectId(uid)})["account_status"] == "DELETION_PENDING"
    r = requests.post(f"{API}/auth/mfa/verify", json={"code": totp_now(secret), "mfa_token": ch["mfa_token"]})
    assert r.status_code == 200 and r.json().get("reactivated") is True, r.text
    assert DB.users.find_one({"_id": ObjectId(uid)})["account_status"] == "ACTIVE"


# --- Google + 2FA => challenge
def test_google_login_mfa_required():
    secret = pyotp.random_base32()
    sub = "TEST_sub_" + uuid.uuid4().hex
    uid, email = mk_user("patient", mfa_enabled=True, mfa_secret=auth.encrypt_data(secret), google_sub=sub)

    async def fake(_t):
        return {"email": email, "sub": sub, "name": "TEST_MFA G"}
    auth.verify_google_access_token = fake
    out = run(auth.google_login(auth.GoogleIn(access_token="x" * 20), Req(), Response()))
    assert out.get("mfa_required") is True and out.get("mfa_token")
    r = requests.post(f"{API}/auth/mfa/verify", json={"code": totp_now(secret), "mfa_token": out["mfa_token"]})
    assert r.status_code == 200 and r.json()["email"] == email
