"""Iteration 52 — Admin redesign: /api/admin/stats (KPIs + todo), doctors-without-onmg, onmg-reminder.
Run: cd /app/backend && python -m pytest tests/test_iter52_admin_redesign.py -o addopts="" -v -n 0
"""
import os
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DEMO_DOC_UID = "6ac4fd4be5d11ff0620d33e0"


@pytest.fixture(scope="module")
def admin_h():
    u = db.users.find_one({"email": "test_admin_shot@example.com"})
    if not u:
        pytest.skip("test admin missing")
    db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    tok = create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0))
    return {"Authorization": f"Bearer {tok}"}


# Stats endpoint
def test_stats_shape(admin_h):
    r = requests.get(f"{API}/admin/stats", headers=admin_h, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("patients", "visible_doctors", "pending_applications", "appointments_month", "active_subscriptions",
              "docsoins_revenue_month_gnf", "revenue_gnf", "revenue_by_district", "todo"):
        assert k in d, k
    for k in ("applications", "secretariat_requests", "expiring", "no_onmg"):
        assert isinstance(d["todo"][k], list)
    assert d["pending_applications"] == len(d["todo"]["applications"])
    assert all(x["quartier"] not in ("—", "", None) for x in d["revenue_by_district"])
    assert all(isinstance(d[k], int) for k in ("patients", "visible_doctors", "appointments_month", "active_subscriptions"))


def test_stats_requires_admin():
    assert requests.get(f"{API}/admin/stats", timeout=30).status_code in (401, 403)
    p = db.users.find_one({"email": "patient@keneya.gn"})
    h = {"Authorization": f"Bearer {create_access_token(str(p['_id']), p['email'], p['role'], p.get('token_version', 0))}"}
    assert requests.get(f"{API}/admin/stats", headers=h, timeout=30).status_code == 403


# Sans n° d'Ordre + relance
def test_no_onmg_and_reminder(admin_h):
    prof = db.doctors.find_one({"user_id": DEMO_DOC_UID})
    saved = prof.get("onmg_number")
    saved_rem = prof.get("onmg_reminded_at")
    try:
        db.doctors.update_one({"id": prof["id"]}, {"$set": {"onmg_number": ""}})
        r = requests.get(f"{API}/admin/doctors-without-onmg", headers=admin_h, timeout=30)
        assert r.status_code == 200
        items = r.json()["items"]
        me = [i for i in items if i["id"] == prof["id"]]
        assert me and me[0]["email"] == "dr.diallo@keneya.gn"
        st = requests.get(f"{API}/admin/stats", headers=admin_h, timeout=30).json()
        assert any(x["id"] == prof["id"] for x in st["todo"]["no_onmg"])
        t0 = datetime.now(timezone.utc).isoformat()
        r = requests.post(f"{API}/admin/doctors/{prof['id']}/onmg-reminder", headers=admin_h, timeout=60)
        assert r.status_code == 200, r.text
        assert "email_status" in r.json()
        print("email_status:", r.json()["email_status"])
        after = db.doctors.find_one({"id": prof["id"]})
        assert after.get("onmg_reminded_at") and after["onmg_reminded_at"] >= t0[:19]
        log = db.admin_audit_logs.find_one({"action_type": "ONMG_REMINDER", "target_id": prof["id"]}, sort=[("_id", -1)])
        assert log, "audit ONMG_REMINDER missing"
        r = requests.get(f"{API}/admin/doctors-without-onmg", headers=admin_h, timeout=30)
        me = [i for i in r.json()["items"] if i["id"] == prof["id"]]
        assert me[0].get("onmg_reminded_at")
    finally:
        upd = {"$set": {"onmg_number": saved or "DEMO-0001"}}
        if saved_rem is None:
            upd["$unset"] = {"onmg_reminded_at": ""}
        else:
            upd["$set"]["onmg_reminded_at"] = saved_rem
        db.doctors.update_one({"id": prof["id"]}, upd)
    assert db.doctors.find_one({"id": prof["id"]})["onmg_number"] == "DEMO-0001"


def test_reminder_unknown_404(admin_h):
    r = requests.post(f"{API}/admin/doctors/nope-xyz/onmg-reminder", headers=admin_h, timeout=30)
    assert r.status_code == 404


# Regression on admin listings used by the redesigned pages
@pytest.mark.parametrize("path", ["/admin/settings", "/admin/doctors", "/admin/kyb", "/admin/clinics", "/admin/notifications",
                                  "/admin/doctor-applications"])
def test_admin_get_endpoints(admin_h, path):
    r = requests.get(f"{API}{path}", headers=admin_h, timeout=30)
    assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:200]}"
    assert "ObjectId" not in r.text
