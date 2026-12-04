"""Iteration 49 : Secrétariat (option admin, invitations 72 h, équipe, blocage médical, suspension), Formules admin, comptes démo.
Exécution : cd /app/backend && pytest tests/test_iter49_secretariat.py -n 0 -v
Toutes les données créées sont TEST_/example.com et sont supprimées ; abonnement / option / formules restaurés."""
import asyncio
import copy
import hashlib
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DOC_EMAIL = "dr.diallo@keneya.gn"
SEC_EMAIL = "test_secretaire@example.com"
ADMIN_EMAIL = os.environ.get("SHOT_ADMIN_EMAIL", "souleymaned441@gmail.com")
NEW_SEC = "test_iter49_sec@example.com"
DEFAULTS = {
    "INDEPENDANT": (100000, 1, 0, "addon", 50000, 1),
    "CABINET": (250000, 2, 50, "included", 0, 1),
    "CLINIQUE": (600000, 10, 200, "included", 0, 10),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def cookies(email):
    db.users.update_one({"email": email}, {"$set": {"last_seen_at": now(), "last_activity_at": now()}})
    u = db.users.find_one({"email": email})
    return {"access_token": create_access_token(str(u["_id"]), email, u["role"], u.get("token_version", 0))}


def get(path, email, **kw):
    return requests.get(f"{API}{path}", cookies=cookies(email), timeout=30, **kw)


def post(path, email, **kw):
    return requests.post(f"{API}{path}", cookies=cookies(email), timeout=30, **kw)


def put(path, email, **kw):
    return requests.put(f"{API}{path}", cookies=cookies(email), timeout=30, **kw)


OWNER = str(db.users.find_one({"email": DOC_EMAIL})["_id"])
PATIENT = str(db.users.find_one({"email": "patient@keneya.gn"})["_id"])
DOCTOR_ID = db.doctors.find_one({"user_id": OWNER})["id"]


@pytest.fixture(scope="module", autouse=True)
def snapshot_restore():
    sub = db.subscriptions.find_one({"user_id": OWNER})
    opt = db.secretariat_options.find_one({"owner_id": OWNER})
    plans = db.plan_settings.find_one({"_id": "plans"})
    log_ids = {x["_id"] for x in db.team_log.find({"owner_id": OWNER}, {"_id": 1})}
    sec_ver = db.users.find_one({"email": SEC_EMAIL})
    started = now()
    yield
    db.admin_audit_logs.delete_many({"action_type": {"$in": ["PLAN_UPDATE", "SECRETARIAT_OPTION"]}, "created_at": {"$gte": started}})
    db.subscriptions.replace_one({"_id": sub["_id"]}, sub)
    db.secretariat_options.replace_one({"_id": opt["_id"]}, opt)
    if plans is None:
        db.plan_settings.delete_one({"_id": "plans"})
    else:
        db.plan_settings.replace_one({"_id": "plans"}, plans)
    db.users.delete_many({"email": {"$regex": r"^test_iter49_.*@example\.com$"}})
    db.team_invites.delete_many({"email": {"$regex": r"^test_iter49_.*@example\.com$"}})
    db.team_log.delete_many({"owner_id": OWNER, "_id": {"$nin": list(log_ids)}})
    db.users.update_one({"_id": sec_ver["_id"]}, {"$set": {"account_status": sec_ver.get("account_status", "ACTIVE")},
                                                   "$unset": {"team_suspended_at": ""}})
    db.users.update_many({"team_owner_id": OWNER}, {"$unset": {"team_suspended_at": ""}})


def set_option(enabled, seats):
    r = put(f"/v1/admin/secretariat/{OWNER}", ADMIN_EMAIL, json={"enabled": enabled, "seats": seats})
    assert r.status_code == 200, r.text
    return r.json()


def make_invite(email, hours=72):
    t = secrets.token_urlsafe(32)
    exp = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
    db.team_invites.insert_one({"id": f"test-{secrets.token_hex(4)}", "owner_id": OWNER, "name": "TEST_Iter49 Sec", "email": email,
                                "status": "PENDING", "token_hash": hashlib.sha256(t.encode()).hexdigest(), "created_at": now(), "expires_at": exp})
    return t


class TestSecretariat:
    # GET /secretariat/me structure
    def test_me(self):
        r = get("/v1/secretariat/me", DOC_EMAIL)
        assert r.status_code == 200, r.text
        d = r.json()
        for k in ("active", "seats", "used", "members", "invites", "log"):
            assert k in d
        assert d["active"] is True and d["seats"] == 2 and d["used"] >= 2
        assert any(m["email"] == SEC_EMAIL for m in d["members"])

    # admin option off -> 403 ; seat limit -> 409 ; enabled + seat -> 200
    def test_invite_option_and_seats(self):
        set_option(False, 2)
        r = post("/v1/secretariat/invites", DOC_EMAIL, json={"name": "TEST_Off", "email": "test_iter49_off@example.com"})
        assert r.status_code == 403, r.text
        st = set_option(True, 2)
        assert st["active"] is True
        r = post("/v1/secretariat/invites", DOC_EMAIL, json={"name": "TEST_Full", "email": "test_iter49_full@example.com"})
        assert r.status_code == 409, r.text
        set_option(True, 3)
        r = post("/v1/secretariat/invites", DOC_EMAIL, json={"name": "TEST_Ok", "email": "test_iter49_ok@example.com"})
        assert r.status_code == 200, r.text
        inv = r.json()
        assert "token_hash" not in inv and inv["status"] == "PENDING"
        exp = datetime.fromisoformat(inv["expires_at"]) - datetime.fromisoformat(inv["created_at"])
        assert abs(exp.total_seconds() - 72 * 3600) < 5
        d = get("/v1/secretariat/me", DOC_EMAIL).json()
        assert any(i["email"] == "test_iter49_ok@example.com" for i in d["invites"])
        r = requests.delete(f"{API}/v1/secretariat/invites/{inv['id']}", cookies=cookies(DOC_EMAIL), timeout=30)
        assert r.status_code == 200
        set_option(True, 2)

    # invite accept flow + reuse + expired
    def test_accept_flow(self):
        set_option(True, 3)
        t = make_invite(NEW_SEC)
        r = requests.get(f"{API}/v1/secretariat/invite/{t}", timeout=30)
        assert r.status_code == 200 and r.json()["email"] == NEW_SEC and r.json()["expired"] is False
        r = requests.post(f"{API}/v1/secretariat/invite/{t}/accept", json={"password": "abc"}, timeout=30)
        assert r.status_code in (400, 422), r.text
        r = requests.post(f"{API}/v1/secretariat/invite/{t}/accept", json={"password": "Secr3t@ire2026!"}, timeout=30)
        assert r.status_code == 200, r.text
        u = db.users.find_one({"email": NEW_SEC})
        assert u["role"] == "secretary" and u["team_owner_id"] == OWNER and u["password_hash"].startswith("$2b$")
        r = requests.post(f"{API}/v1/secretariat/invite/{t}/accept", json={"password": "Secr3t@ire2026!"}, timeout=30)
        assert r.status_code == 400
        assert requests.get(f"{API}/v1/secretariat/invite/{t}", timeout=30).status_code == 404
        t2 = make_invite("test_iter49_exp@example.com", hours=-1)
        r = requests.get(f"{API}/v1/secretariat/invite/{t2}", timeout=30)
        assert r.status_code == 200 and r.json()["expired"] is True
        r = requests.post(f"{API}/v1/secretariat/invite/{t2}/accept", json={"password": "Secr3t@ire2026!"}, timeout=30)
        assert r.status_code == 400
        db.team_invites.delete_one({"email": "test_iter49_exp@example.com"})

    # medical block for secretaries
    def test_medical_block(self):
        for p in (f"/prescriptions/patient/{PATIENT}", f"/records/{PATIENT}", f"/reports/patient/{PATIENT}"):
            r = get(p, SEC_EMAIL)
            assert r.status_code == 403, (p, r.status_code, r.text)
            assert "réservé au médecin" in r.json()["detail"]
        r = post("/consultations/finish", SEC_EMAIL, json={})
        assert r.status_code == 403, r.text
        assert get("/clinics/mine", SEC_EMAIL).status_code == 200
        assert get("/appointments/doctor", SEC_EMAIL, params={"doctor_id": DOCTOR_ID}).status_code == 200
        assert get("/billing/journal", SEC_EMAIL, params={"doctor_id": DOCTOR_ID}).status_code == 200
        # doctor still allowed
        assert get(f"/prescriptions/patient/{PATIENT}", DOC_EMAIL).status_code == 200

    # automatic suspension on subscription expiry, then restore
    def test_expiry_suspension(self):
        sub = db.subscriptions.find_one({"user_id": OWNER})
        try:
            db.subscriptions.update_one({"user_id": OWNER}, {"$set": {"expires_at": "2020-01-01T00:00:00+00:00"}})
            r = get("/clinics/mine", SEC_EMAIL)
            assert r.status_code == 402, r.text
            assert "Accès secrétariat suspendu" in r.json()["detail"]
            assert db.users.find_one({"email": SEC_EMAIL}).get("team_suspended_at")
            me = get("/v1/secretariat/me", DOC_EMAIL).json()
            assert me["active"] is False and me["reason"] == "SUBSCRIPTION_EXPIRED"
            assert any(m["status"] == "SUSPENDED_PLAN" for m in me["members"])
        finally:
            db.subscriptions.update_one({"user_id": OWNER}, {"$set": {"expires_at": sub["expires_at"], "status": sub["status"]}})
        assert get("/clinics/mine", SEC_EMAIL).status_code == 200
        get("/v1/secretariat/me", DOC_EMAIL)
        assert not db.users.find_one({"email": SEC_EMAIL}).get("team_suspended_at")

    # suspend / resume / remove member by doctor
    def test_member_actions(self):
        u = db.users.find_one({"email": NEW_SEC})
        if not u:
            pytest.skip("accept flow user missing")
        db.users.update_one({"_id": u["_id"]}, {"$set": {"mfa_enabled": True}})
        mid = str(u["_id"])
        r = post(f"/v1/secretariat/members/{mid}/suspend", DOC_EMAIL)
        assert r.status_code == 200 and r.json()["status"] == "SUSPENDED"
        r = get("/clinics/mine", NEW_SEC)
        assert r.status_code == 403
        r = post(f"/v1/secretariat/members/{mid}/resume", DOC_EMAIL)
        assert r.status_code == 200 and r.json()["status"] == "ACTIVE"
        assert get("/clinics/mine", NEW_SEC).status_code == 200
        r = post(f"/v1/secretariat/members/{mid}/bogus", DOC_EMAIL)
        assert r.status_code == 404
        r = post(f"/v1/secretariat/members/{mid}/remove", DOC_EMAIL)
        assert r.status_code == 200
        assert db.users.find_one({"_id": u["_id"]})["account_status"] == "REVOKED"
        me = get("/v1/secretariat/me", DOC_EMAIL).json()
        assert all(m["email"] != NEW_SEC for m in me["members"])
        set_option(True, 2)

    # suspended secretary + demo email blocked at login (in-process, Turnstile bypassed)
    def test_login_blocks_inprocess(self):
        import auth as auth_mod

        async def noop(*a, **k):
            return None

        auth_mod.verify_turnstile = noop
        import httpx
        from server import app

        async def run():
            res = {}
            db.users.update_one({"email": SEC_EMAIL}, {"$set": {"account_status": "SUSPENDED"}})
            try:
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://docsoins-preview--3xiep77t.preview.emergentagent.com") as c:
                    r = await c.post("/api/auth/login", json={"email": SEC_EMAIL, "password": "Secr3t@ire2026!", "turnstile_token": "x"})
                    res["suspended"] = (r.status_code, r.json().get("detail"))
                    r = await c.post("/api/auth/login", json={"email": "patient@keneya.gn", "password": "wrong", "turnstile_token": "x"},
                                     headers={"Origin": "https://www.docsoins.com"})
                    res["demo_prod"] = (r.status_code, r.json().get("detail"))
            finally:
                db.users.update_one({"email": SEC_EMAIL}, {"$set": {"account_status": "ACTIVE"}})
                db.login_attempts.delete_many({"email": {"$in": [SEC_EMAIL, "patient@keneya.gn"]}})
            return res

        res = asyncio.run(run())
        assert res["suspended"][0] == 403 and "suspendu" in res["suspended"][1], res
        assert res["demo_prod"][0] == 403 and "démonstration" in res["demo_prod"][1], res


    # doctor "Demander l'activation" -> PENDING, duplicate 409, admin enabling closes request
    def test_request_activation(self):
        start = now()
        set_option(False, 2)
        try:
            r = post("/v1/secretariat/request", DOC_EMAIL)
            assert r.status_code == 200 and r.json()["status"] == "PENDING", r.text
            assert post("/v1/secretariat/request", DOC_EMAIL).status_code == 409
            me = get("/v1/secretariat/me", DOC_EMAIL).json()
            assert me["request"] and me["request"]["status"] == "PENDING" and me["active"] is False
            row = next(i for i in get("/v1/admin/secretariat", ADMIN_EMAIL).json()["items"] if i["user_id"] == OWNER)
            assert row["request"]
        finally:
            set_option(True, 2)
        assert get("/v1/secretariat/me", DOC_EMAIL).json()["request"] is None
        db.secretariat_requests.delete_many({"owner_id": OWNER, "created_at": {"$gte": start}})
        db.notifications.delete_many({"title": "Demande d'activation du secrétariat", "created_at": {"$gte": start}})


class TestPlansAndDemo:
    # admin edits plan -> public list reflects -> restore
    def test_admin_plan_edit(self):
        r = get("/v1/admin/plans", ADMIN_EMAIL)
        assert r.status_code == 200
        items = {p["id"]: p for p in r.json()["items"]}
        assert set(items) == {"INDEPENDANT", "CABINET", "CLINIQUE"}
        cab = copy.deepcopy(items["CABINET"])
        body = {k: cab[k] for k in ("name", "description", "price_gnf", "practitioners", "secretariat", "secretary_seats", "addon_price_gnf", "ai_quota")}
        body["price_gnf"] = 260000
        r = put("/v1/admin/plans/CABINET", ADMIN_EMAIL, json=body)
        assert r.status_code == 200 and r.json()["price_gnf"] == 260000
        pub = {p["id"]: p for p in requests.get(f"{API}/v1/subscriptions/plans", timeout=30).json()["items"]}
        assert pub["CABINET"]["price_gnf"] == 260000
        assert put("/v1/admin/plans/FOO", ADMIN_EMAIL, json=body).status_code == 404
        assert put("/v1/admin/plans/CABINET", DOC_EMAIL, json=body).status_code == 403
        bad = {**body, "secretariat": "weird"}
        assert put("/v1/admin/plans/CABINET", ADMIN_EMAIL, json=bad).status_code == 422
        body["price_gnf"] = 250000
        assert put("/v1/admin/plans/CABINET", ADMIN_EMAIL, json=body).status_code == 200

    # defaults after restore
    def test_defaults(self):
        pub = {p["id"]: p for p in requests.get(f"{API}/v1/subscriptions/plans", timeout=30).json()["items"]}
        for k, (price, seats, ai, mode, addon, prac) in DEFAULTS.items():
            p = pub[k]
            assert (p["price_gnf"], p["secretary_seats"], p["ai_quota"], p["secretariat"], p["addon_price_gnf"], p["practitioners"]) == \
                (price, seats, ai, mode, addon, prac), (k, p)

    # admin secretariat list
    def test_admin_secretariat_list(self):
        r = get("/v1/admin/secretariat", ADMIN_EMAIL)
        assert r.status_code == 200
        row = next(i for i in r.json()["items"] if i["user_id"] == OWNER)
        assert row["enabled"] is True and row["seats"] == 2
        r = put(f"/v1/admin/secretariat/{OWNER}", ADMIN_EMAIL, json={"enabled": True, "seats": 2, "start_date": "2026-05-02", "end_date": "2026-01-01"})
        assert r.status_code == 400

    # demo config
    def test_demo_config(self):
        r = requests.get(f"{API}/config/demo", timeout=30)
        assert r.status_code == 200 and r.json()["enabled"] is True and len(r.json()["accounts"]) == 3
        r = requests.get(f"{API}/config/demo", headers={"Origin": "https://www.docsoins.com"}, timeout=30)
        assert r.json() == {"enabled": False, "accounts": []}
