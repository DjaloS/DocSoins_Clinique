"""Iteration 19 — Admin team management (SUPER_ADMIN / ADMIN_STAFF)."""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://docsoins-preview--3xiep77t.preview.emergentagent.com").rstrip("/")
SUPER = {"email": "souleymaned441@gmail.com", "password": "Keneya2026!"}
DOCTOR = {"email": "dr.diallo@keneya.gn", "password": "Passer123!"}


def _login(creds):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=creds, timeout=20)
    assert r.status_code == 200, f"login {creds['email']}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def super_session():
    return _login(SUPER)


@pytest.fixture(scope="module")
def created_members():
    members = []
    yield members
    # cleanup via Mongo
    try:
        from pymongo import MongoClient
        from bson import ObjectId
        mc = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
        db_name = os.environ.get("DB_NAME", "keneya_sante_guinee")
        db = mc[db_name]
        for m in members:
            db.admin_users.delete_many({"id": m["id"]})
            try:
                db.users.delete_many({"_id": ObjectId(m["id"])})
            except Exception:
                db.users.delete_many({"email": m["email"]})
        mc.close()
    except Exception as e:
        print("cleanup error:", e)


# ---------- GET /list ----------
def test_list_requires_super_admin(super_session):
    r = super_session.get(f"{BASE_URL}/api/v1/admin/team")
    assert r.status_code == 200, r.text
    assert "items" in r.json()


def test_list_forbidden_for_doctor():
    s = _login(DOCTOR)
    r = s.get(f"{BASE_URL}/api/v1/admin/team")
    assert r.status_code == 403


# ---------- POST create member ----------
def test_create_member_returns_temp_password(super_session, created_members):
    ts = int(time.time())
    body = {"first_name": "Test", "last_name": "User", "email": f"test_iter19_{ts}@example.org"}
    r = super_session.post(f"{BASE_URL}/api/v1/admin/team", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["email"] == body["email"]
    assert data["role"] == "ADMIN_STAFF"
    assert data["is_active"] is True
    assert "temporary_password" in data and len(data["temporary_password"]) >= 12
    created_members.append({"id": data["id"], "email": data["email"], "temporary_password": data["temporary_password"]})


def test_create_member_duplicate_email(super_session, created_members):
    body = {"first_name": "Dup", "last_name": "User", "email": created_members[0]["email"]}
    r = super_session.post(f"{BASE_URL}/api/v1/admin/team", json=body)
    assert r.status_code == 400


# ---------- ADMIN_STAFF restrictions ----------
def test_admin_staff_can_login_but_cannot_access_team(created_members):
    m = created_members[0]
    s = _login({"email": m["email"], "password": m["temporary_password"]})
    # /me works
    me = s.get(f"{BASE_URL}/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    # team listing forbidden
    r = s.get(f"{BASE_URL}/api/v1/admin/team")
    assert r.status_code == 403
    # super admin password route forbidden
    r2 = s.post(f"{BASE_URL}/api/v1/admin/team/super-admin/password",
                json={"current_password": "x", "new_password": "AnotherStrong1!"})
    assert r2.status_code == 403


# ---------- Revocation ----------
def test_revoke_member_and_session_invalidated(super_session, created_members):
    m = created_members[0]
    staff = _login({"email": m["email"], "password": m["temporary_password"]})
    # ensure session works first
    assert staff.get(f"{BASE_URL}/api/auth/me").status_code == 200

    # revoke
    r = super_session.patch(f"{BASE_URL}/api/v1/admin/team/{m['id']}/status", json={"is_active": False})
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is False

    # existing session now fails (403)
    me2 = staff.get(f"{BASE_URL}/api/auth/me")
    # Session must fail; token_version bump yields 401 OR account_status REVOKED yields 403
    assert me2.status_code in (401, 403), me2.status_code

    # re-login forbidden
    r2 = requests.post(f"{BASE_URL}/api/auth/login",
                       json={"email": m["email"], "password": m["temporary_password"]}, timeout=20)
    assert r2.status_code == 403


def test_reactivation_returns_400(super_session, created_members):
    m = created_members[0]
    r = super_session.patch(f"{BASE_URL}/api/v1/admin/team/{m['id']}/status", json={"is_active": True})
    assert r.status_code == 400


def test_revoke_super_admin_returns_400(super_session):
    r = super_session.get(f"{BASE_URL}/api/v1/admin/team")
    items = r.json()["items"]
    sa = next((x for x in items if x["role"] == "SUPER_ADMIN"), None)
    assert sa is not None
    r2 = super_session.patch(f"{BASE_URL}/api/v1/admin/team/{sa['id']}/status", json={"is_active": False})
    assert r2.status_code == 400


# ---------- Super admin password ----------
def test_super_admin_wrong_current_password(super_session):
    r = super_session.post(f"{BASE_URL}/api/v1/admin/team/super-admin/password",
                            json={"current_password": "WrongPass123!", "new_password": "NewStrongPass123!"})
    assert r.status_code == 400


def test_super_admin_weak_new_password(super_session):
    r = super_session.post(f"{BASE_URL}/api/v1/admin/team/super-admin/password",
                            json={"current_password": SUPER["password"], "new_password": "weak"})
    assert r.status_code == 400
