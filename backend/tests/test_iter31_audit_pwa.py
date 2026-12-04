"""Iter31 — SecOps audit log + team + change_password + PWA assets."""
import os
import sys
import pytest
import requests
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from auth import create_access_token  # noqa: E402
from pymongo import MongoClient  # noqa: E402
from bson import ObjectId  # noqa: E402

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else None
if not BASE_URL:
    # Fallback: read from frontend .env
    for line in Path("/app/frontend/.env").read_text().splitlines():
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
            break

client = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def _mint(email):
    u = client.users.find_one({"email": email})
    assert u, f"user {email} not found"
    return create_access_token(
        str(u["_id"]), u["email"], u["role"],
        u.get("token_version", 0), bool(u.get("is_profile_incomplete"))
    ), u


def _cookies(token):
    return {"access_token": token}


@pytest.fixture(scope="module")
def super_admin():
    tok, u = _mint("souleymaned441@gmail.com")
    return {"token": tok, "user": u}


@pytest.fixture(scope="module")
def patient():
    tok, u = _mint("patient@keneya.gn")
    return {"token": tok, "user": u}


@pytest.fixture(scope="module")
def doctor():
    tok, u = _mint("dr.diallo@keneya.gn")
    return {"token": tok, "user": u}


# ---- 1. Audit-logs auth matrix ----
class TestAuditLogsAuth:
    def test_no_auth_401(self):
        r = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs")
        assert r.status_code == 401, r.text

    def test_patient_403(self, patient):
        r = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies=_cookies(patient["token"]))
        assert r.status_code == 403, r.text

    def test_doctor_403(self, doctor):
        r = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies=_cookies(doctor["token"]))
        assert r.status_code == 403, r.text

    def test_super_admin_200(self, super_admin):
        r = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies=_cookies(super_admin["token"]))
        assert r.status_code == 200, r.text
        data = r.json()
        assert "items" in data
        items = data["items"]
        # Desc sort check
        if len(items) >= 2:
            assert items[0]["created_at"] >= items[1]["created_at"]
        # Each must have fields
        for it in items[:5]:
            assert "action_type" in it
            assert "created_at" in it
            assert "actor_id" in it
            assert "actor_email" in it or it.get("actor_email") is None
            assert "actor_name" in it or it.get("actor_name") is None


# ---- 2. ADD_TEAM, then REVOKE_TEAM ----
class TestTeamAuditFlow:
    test_email = "test_audit_member@nimbasoins-test.com"

    def test_add_team_logs_action(self, super_admin):
        # Clean up any prior
        existing = client.users.find_one({"email": self.test_email})
        if existing:
            client.admin_users.delete_many({"user_id": str(existing["_id"])})
            client.users.delete_one({"_id": existing["_id"]})

        r = requests.post(
            f"{BASE_URL}/api/v1/admin/team",
            json={"first_name": "TEST", "last_name": "Audit", "email": self.test_email},
            cookies=_cookies(super_admin["token"]),
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["email"] == self.test_email
        assert "temporary_password" in body
        member_id = body["id"]
        TestTeamAuditFlow.member_id = member_id

        # Check audit log
        logs = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies=_cookies(super_admin["token"])).json()["items"]
        add_entries = [l for l in logs if l["action_type"] == "ADD_TEAM" and l["target_id"] == member_id]
        assert add_entries, "ADD_TEAM log missing"
        assert self.test_email in add_entries[0]["details"]

    def test_revoke_team_logs_action(self, super_admin):
        member_id = TestTeamAuditFlow.member_id
        r = requests.patch(
            f"{BASE_URL}/api/v1/admin/team/{member_id}/status",
            json={"is_active": False},
            cookies=_cookies(super_admin["token"]),
        )
        assert r.status_code == 200, r.text

        logs = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies=_cookies(super_admin["token"])).json()["items"]
        rev = [l for l in logs if l["action_type"] == "REVOKE_TEAM" and l["target_id"] == member_id]
        assert rev, "REVOKE_TEAM log missing"

    def test_cleanup(self):
        u = client.users.find_one({"email": TestTeamAuditFlow.test_email})
        if u:
            client.admin_users.delete_many({"user_id": str(u["_id"])})
            client.users.delete_one({"_id": u["_id"]})
        # Delete audit entries for this target
        client.admin_audit_logs.delete_many({"target_id": str(u["_id"]) if u else TestTeamAuditFlow.member_id})


# ---- 3. APPROVE_DOCTOR ----
class TestApproveDoctorAudit:
    """Insert a TEST pending doctor + user, call approve endpoint, assert log, cleanup."""
    test_doc_id = None
    test_user_id = None

    def test_approve_doctor_logs(self, super_admin):
        import uuid
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        # Create TEST user for doctor
        uid = client.users.insert_one({
            "email": "test_doc_audit@nimbasoins-test.com",
            "password_hash": "x", "name": "TEST Doctor", "role": "doctor",
            "token_version": 0, "created_at": now, "account_status": "PENDING",
        }).inserted_id
        doc_id = str(uuid.uuid4())
        client.doctors.insert_one({
            "id": doc_id, "user_id": str(uid), "name": "TEST Dr Audit",
            "specialty": "Médecine générale", "district": "Kaloum", "clinic_id": None,
            "is_verified_by_admin": False, "status": "PENDING", "created_at": now,
            "modes": ["in_person"], "price_gnf": 100000, "duration_min": 30,
        })
        TestApproveDoctorAudit.test_user_id = uid
        TestApproveDoctorAudit.test_doc_id = doc_id

        rv = requests.post(
            f"{BASE_URL}/api/v1/admin/doctors/{doc_id}/approve",
            cookies=_cookies(super_admin["token"]),
        )
        assert rv.status_code == 200, rv.text
        logs = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies=_cookies(super_admin["token"])).json()["items"]
        appr = [l for l in logs if l["action_type"] == "APPROVE_DOCTOR" and l["target_id"] == doc_id]
        assert appr, "APPROVE_DOCTOR log missing for TEST doctor"
        assert "TEST Dr Audit" in appr[0]["details"]

    def test_cleanup_doctor(self):
        if TestApproveDoctorAudit.test_doc_id:
            client.doctors.delete_one({"id": TestApproveDoctorAudit.test_doc_id})
            client.schedules.delete_many({"doctor_id": TestApproveDoctorAudit.test_doc_id})
            client.slots.delete_many({"doctor_id": TestApproveDoctorAudit.test_doc_id})
            client.admin_audit_logs.delete_many({"target_id": TestApproveDoctorAudit.test_doc_id})
        if TestApproveDoctorAudit.test_user_id:
            client.users.delete_one({"_id": TestApproveDoctorAudit.test_user_id})


# ---- 4. CHANGE_PASSWORD (temp -> original) ----
class TestChangePasswordAudit:
    def test_change_and_restore(self, super_admin):
        orig = "Keneya2026!"
        temp = "TempAudit2026!X"
        # Change to temp
        r = requests.post(
            f"{BASE_URL}/api/v1/admin/team/super-admin/password",
            json={"current_password": orig, "new_password": temp},
            cookies=_cookies(super_admin["token"]),
        )
        assert r.status_code == 200, r.text

        # Re-mint token (token_version incremented)
        u = client.users.find_one({"email": "souleymaned441@gmail.com"})
        new_tok = create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0))
        logs = requests.get(f"{BASE_URL}/api/v1/admin/audit-logs", cookies={"access_token": new_tok}).json()["items"]
        cp = [l for l in logs if l["action_type"] == "CHANGE_PASSWORD"]
        assert cp, "CHANGE_PASSWORD log missing"

        # Restore
        r2 = requests.post(
            f"{BASE_URL}/api/v1/admin/team/super-admin/password",
            json={"current_password": temp, "new_password": orig},
            cookies={"access_token": new_tok},
        )
        assert r2.status_code == 200, r2.text


# ---- 5. PWA assets ----
class TestPWAAssets:
    def test_manifest(self):
        r = requests.get(f"{BASE_URL}/manifest.json")
        assert r.status_code == 200, r.text
        m = r.json()
        assert m["name"] == "NimbaSoins"
        assert m["theme_color"] == "#009460"
        assert m["display"] == "standalone"
        assert any("logo-nimbasoins.svg" in (i.get("src") or "") for i in m["icons"])

    def test_logo_svg(self):
        r = requests.get(f"{BASE_URL}/logo-nimbasoins.svg")
        assert r.status_code == 200
        assert "svg" in r.headers.get("Content-Type", "").lower()

    def test_service_worker(self):
        r = requests.get(f"{BASE_URL}/service-worker.js")
        assert r.status_code == 200
        ct = r.headers.get("Content-Type", "").lower()
        assert "javascript" in ct or "application/javascript" in ct, ct

    def test_index_theme_color_meta(self):
        r = requests.get(f"{BASE_URL}/")
        assert r.status_code == 200
        assert "#009460" in r.text
