# Iteration 101 : inscription/connexion patient par téléphone, verrouillage, mot de passe oublié, rattachement au cabinet,
# mot de passe provisoire, ajout d'e-mail, suppression de compte, drapeau admin phone_signup_enabled.
# Turnstile réel en aperçu : register/login téléphone appelés en process (ASGI, verify_turnstile neutralisé) ; le reste via l'URL publique.
import asyncio
import hashlib
import os
import sys
import uuid
from datetime import datetime, timezone

import httpx
import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

import server  # noqa: E402
from routers import phone_auth  # noqa: E402


async def _ok(*a, **k):
    return None
phone_auth.verify_turnstile = _ok
LOOP = asyncio.new_event_loop()
S = {"users": [], "uas": [], "appts": [], "keys": []}
PW = "TESTpass123"


def inproc(path, body, ua=None):
    ua = ua or f"TEST-UA-{uuid.uuid4().hex}"
    S["uas"].append(ua)

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="https://test") as c:
            return await c.post(path, json=body, headers={"User-Agent": ua})
    r = LOOP.run_until_complete(go())
    return r, r.cookies.get("access_token")


def pub(method, path, token=None, **kw):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.request(method, f"{BASE_URL}/api{path}", headers=h, timeout=30, **kw)


def sec_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "secretariat@keneya.gn", "password": os.environ["SEED_USER_PASSWORD"]}, timeout=30)
    assert r.status_code == 200
    return r.cookies.get("access_token")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for uid in S["users"]:
        DB.users.delete_one({"_id": ObjectId(uid)})
        DB.record_access_log.delete_many({"patient_id": uid})
        DB.record_shares.delete_many({"patient_id": uid})
        DB.notifications.delete_many({"user_id": uid})
        DB.password_resets.delete_many({"user_id": uid}); DB.password_reset_tokens.delete_many({"user_id": uid})
    DB.appointments.delete_many({"id": {"$in": S["appts"]}})
    for ua in S["uas"]:
        DB.phone_signups.delete_many({"device": hashlib.sha256(f"127.0.0.1|{ua}".encode()).hexdigest()})
    DB.login_attempts.delete_many({"email": {"$in": ["phone:+224622123456", "phone:+33612345678"]}})
    DB.app_settings.update_one({"_id": "global"}, {"$unset": {"phone_signup_enabled": ""}})


class TestPhoneFlow:
    def test_01_walkin_then_register_gn(self):
        sec = DB.users.find_one({"email": "secretariat@keneya.gn"})
        doc = DB.doctors.find_one({"user_id": str(DB.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"])})
        wid = str(DB.users.insert_one({"email": f"patient-{uuid.uuid4().hex[:12]}@sans-email.guidoc", "name": "TEST_Walkin Mariam", "phone": "+224622123456",
                                       "role": "patient", "walk_in": True, "created_by": str(sec["_id"]), "managed_doctor_id": doc["id"], "token_version": 0,
                                       "birth_date": "1990-01-01", "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id)
        S["users"].append(wid)
        S["wid"], S["doctor_id"] = wid, doc["id"]
        aid = f"TEST_appt_{uuid.uuid4().hex[:8]}"
        DB.appointments.insert_one({"id": aid, "patient_id": wid, "doctor_id": doc["id"], "date": "2026-06-01", "start_time": "10:00", "end_time": "10:30",
                                    "status": "CONFIRMED", "created_at": datetime.now(timezone.utc).isoformat()})
        S["appts"].append(aid)
        r, tok = inproc("/api/auth/phone/register", {"name": "Mariam TEST_Camara", "phone": "622123456", "country": "GN", "password": PW, "turnstile_token": "x"})
        assert r.status_code == 200, r.text
        u = r.json()
        S["users"].append(u["id"]); S["gn"], S["gn_tok"] = u["id"], tok
        assert u["login_phone"] == "+224622123456" and u["phone"] == "+224 622 12 34 56"
        assert u["email"] is None and u["has_email"] is False and u["role"] == "patient" and tok

    def test_02_register_fr(self):
        r, tok = inproc("/api/auth/phone/register", {"name": "TEST_Fr Dupont", "phone": "612345678", "country": "FR", "password": PW, "turnstile_token": "x"})
        assert r.status_code == 200, r.text
        u = r.json(); S["users"].append(u["id"]); S["fr"], S["fr_tok"] = u["id"], tok
        assert u["login_phone"] == "+33612345678" and u["phone"] == "+33 6 12 34 56 78" and u["has_email"] is False

    def test_03_duplicate_bad_pw_invalid(self):
        r, _ = inproc("/api/auth/phone/register", {"name": "TEST_Dup", "phone": "622 12 34 56", "country": "GN", "password": PW, "turnstile_token": "x"})
        assert r.status_code == 409 and r.json()["detail"] == "Ce numéro a déjà un compte. Connectez-vous."
        r, _ = inproc("/api/auth/phone/register", {"name": "TEST_Dup", "phone": "622999888", "country": "GN", "password": "abcdefghij", "turnstile_token": "x"})
        assert r.status_code == 400
        r, _ = inproc("/api/auth/phone/register", {"name": "TEST_Dup", "phone": "12345", "country": "GN", "password": PW, "turnstile_token": "x"})
        assert r.status_code in (400, 422)

    def test_04_device_rate_limit(self):
        ua = f"TEST-UA-rl-{uuid.uuid4().hex}"
        codes = [inproc("/api/auth/phone/register", {"name": "TEST_Rl", "phone": "622123456", "country": "GN", "password": PW, "turnstile_token": "x"}, ua)[0].status_code for _ in range(6)]
        assert all(c == 409 for c in codes), codes  # les doublons ne consomment plus le quota de 5 créations

    def test_05_public_without_turnstile(self):
        r = pub("POST", "/auth/phone/register", json={"name": "TEST_x", "phone": "622000001", "country": "GN", "password": PW})
        assert r.status_code == 400

    def test_06_claim_none_no_walkin_data(self):
        r = pub("GET", "/patients/claim", S["gn_tok"])
        assert r.status_code == 200 and r.json()["candidate"] is None
        r = pub("GET", "/appointments/mine", S["gn_tok"])
        assert r.status_code == 200 and r.json()["total"] == 0
        r = pub("GET", f"/records/{S['wid']}", S["gn_tok"])
        assert r.status_code in (403, 404), r.status_code

    def test_07_login_and_lockout(self):
        r, _ = inproc("/api/auth/phone/login", {"phone": "612345678", "country": "FR", "password": PW, "turnstile_token": "x"})
        assert r.status_code == 200 and r.json()["login_phone"] == "+33612345678"
        codes = [inproc("/api/auth/phone/login", {"phone": "612345678", "country": "FR", "password": "wrong1234", "turnstile_token": "x"})[0].status_code for _ in range(5)]
        assert codes == [401] * 5
        r, _ = inproc("/api/auth/phone/login", {"phone": "612345678", "country": "FR", "password": PW, "turnstile_token": "x"})
        assert r.status_code == 429

    def test_08_forgot_none(self):
        r = pub("POST", "/auth/phone/forgot", json={"phone": "622123456", "country": "GN"})
        assert r.status_code == 200 and r.json() == {"mode": "none"}
        r = pub("POST", "/auth/phone/forgot", json={"phone": "622777666", "country": "GN"})
        assert r.json() == {"mode": "none"}

    def test_09_secretary_find_and_temp_forbidden(self):
        t = sec_token(); S["sec"] = t
        r = pub("GET", "/staff/online-account", t, params={"phone": "622123456", "country": "GN"})
        assert r.status_code == 200 and r.json()["id"] == S["gn"] and r.json()["followed"] is False
        r = pub("POST", "/staff/online-account/temp-password", t, json={"account_id": S["gn"]})
        assert r.status_code == 403
        r = pub("POST", "/staff/online-account/link", t, json={"account_id": S["gn"], "patient_id": S["fr"]})
        assert r.status_code == 403
        r = pub("GET", "/staff/online-account", t, params={"phone": "622777666", "country": "GN"})
        assert r.status_code == 404
        r = pub("GET", "/staff/online-account", S["gn_tok"], params={"phone": "622123456", "country": "GN"})
        assert r.status_code == 403

    def test_10_link(self):
        r = pub("POST", "/staff/online-account/link", S["sec"], json={"account_id": S["gn"], "patient_id": S["wid"]})
        assert r.status_code == 200, r.text
        assert DB.users.find_one({"_id": ObjectId(S["gn"])}) is None
        w = DB.users.find_one({"_id": ObjectId(S["wid"])})
        assert w["login_phone"] == "+224622123456" and w["walk_in"] is False and w.get("claimed_at")
        assert DB.record_access_log.find_one({"patient_id": S["wid"], "action": {"$regex": "Rattachement"}})
        assert pub("GET", "/patients/claim", S["gn_tok"]).status_code == 401  # ancienne session invalidée
        r = pub("POST", "/staff/online-account/link", S["sec"], json={"account_id": S["wid"], "patient_id": S["wid"]})
        assert r.status_code == 404  # plus un walk-in

    def test_11_temp_password_force_change(self):
        r = pub("POST", "/staff/online-account/temp-password", S["sec"], json={"account_id": S["wid"]})
        assert r.status_code == 200, r.text
        tmp = r.json()["temp_password"]; S["tmp"] = tmp
        assert DB.record_access_log.find_one({"patient_id": S["wid"], "action": {"$regex": "provisoire"}})
        r, tok = inproc("/api/auth/phone/login", {"phone": "622123456", "country": "GN", "password": tmp, "turnstile_token": "x"})
        assert r.status_code == 200 and r.json().get("must_change_password") is True
        assert r.json()["name"] == "Mariam TEST_Camara"
        r = pub("GET", "/appointments/mine", tok)
        assert r.json()["total"] == 1  # dossier fusionné visible après rattachement
        assert pub("POST", "/auth/change-password", tok, json={"current_password": "bad", "new_password": "Newpass123"}).status_code == 401
        assert pub("POST", "/auth/change-password", tok, json={"current_password": tmp, "new_password": "nodigitss"}).status_code == 400
        r = pub("POST", "/auth/change-password", tok, json={"current_password": tmp, "new_password": "Newpass123"})
        assert r.status_code == 200 and r.json().get("must_change_password") is False
        r, tok = inproc("/api/auth/phone/login", {"phone": "622123456", "country": "GN", "password": "Newpass123", "turnstile_token": "x"})
        assert r.status_code == 200 and not r.json().get("must_change_password")
        S["w_tok"] = tok

    def test_12_add_email(self):
        email = f"test_phone101_{uuid.uuid4().hex[:6]}@example.com"
        r = pub("POST", "/auth/email/add-code", S["w_tok"], json={"email": "patient@keneya.gn"})
        assert r.status_code == 409
        r = pub("POST", "/auth/email/add-code", S["w_tok"], json={"email": email})
        assert r.status_code == 200 and r.json()["sent_to"] == email
        assert pub("POST", "/auth/email/add-code", S["w_tok"], json={"email": email}).status_code == 429
        DB.users.update_one({"_id": ObjectId(S["wid"])}, {"$set": {"email_add.hash": hashlib.sha256(b"123456").hexdigest()}})
        assert pub("POST", "/auth/email/verify", S["w_tok"], json={"code": "000000"}).status_code == 400
        r = pub("POST", "/auth/email/verify", S["w_tok"], json={"code": "123456"})
        assert r.status_code == 200 and r.json()["has_email"] is True and r.json()["email"] == email
        r = pub("POST", "/auth/phone/forgot", json={"phone": "622123456", "country": "GN"})
        assert r.json() == {"mode": "email"}

    def test_13_delete_phone_no_email(self):
        DB.login_attempts.delete_many({"email": "phone:+33612345678"})
        r = pub("GET", "/account/deletion", S["fr_tok"])
        assert r.status_code == 200 and r.json()["needs_password"] is True and r.json()["email"] is None
        assert pub("POST", "/account/deletion/confirm", S["fr_tok"], json={"password": "wrong1234", "confirm": "SUPPRIMER"}).status_code == 401
        assert pub("POST", "/account/deletion/confirm", S["fr_tok"], json={"confirm": "SUPPRIMER"}).status_code == 401
        r = pub("POST", "/account/deletion/confirm", S["fr_tok"], json={"password": PW, "confirm": "SUPPRIMER"})
        assert r.status_code == 200 and "purge_on" in r.json()
        assert DB.users.find_one({"_id": ObjectId(S["fr"])})["account_status"] == "DELETION_PENDING"

    def test_14_flag_disabled(self):
        DB.app_settings.update_one({"_id": "global"}, {"$set": {"phone_signup_enabled": False}})
        try:
            assert pub("GET", "/config").json()["phone_signup_enabled"] is False
            assert pub("POST", "/auth/phone/register", json={"name": "TEST_x", "phone": "622000001", "country": "GN", "password": PW}).status_code == 403
            assert pub("POST", "/auth/phone/login", json={"phone": "622123456", "country": "GN", "password": PW}).status_code == 403
        finally:
            DB.app_settings.update_one({"_id": "global"}, {"$unset": {"phone_signup_enabled": ""}})
        assert pub("GET", "/config").json()["phone_signup_enabled"] is True
