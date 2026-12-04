"""Iter41 extras: 12h idle logout for pros, AI per-doctor quota semantics, DLR webhook path, step-up guard on admin AI.
Run: cd /app/backend && python -m pytest tests/test_iter41_extra.py -v -n0
"""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

BASE = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0]
API = BASE + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
START = datetime.now(timezone.utc).isoformat()


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def ctx():
    did = db.users.insert_one({"email": f"test_i41x_{uuid.uuid4().hex[:6]}@example.com", "name": "TEST Idle Doc", "role": "doctor",
                               "mfa_enabled": True, "token_version": 0}).inserted_id
    aid = db.users.insert_one({"email": f"test_i41x_adm_{uuid.uuid4().hex[:6]}@example.com", "name": "TEST Adm", "role": "admin",
                               "mfa_enabled": True, "token_version": 0}).inserted_id
    db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "role": "SUPER_ADMIN", "is_active": True})
    diallo = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    prof = db.doctors.find_one({"user_id": str(diallo["_id"])})
    yield {"doc": db.users.find_one({"_id": did}), "adm": db.users.find_one({"_id": aid}), "diallo": diallo, "did": prof["id"]}
    db.users.delete_many({"_id": {"$in": [did, aid]}})
    db.admin_users.delete_many({"user_id": str(aid)})
    db.ai_settings.delete_many({})
    db.doctors.update_one({"id": prof["id"]}, {"$unset": {"ai": ""}})
    db.ai_settings_log.delete_many({"at": {"$gte": START}})


# Idle logout (12h) for professionals
def test_pro_idle_12h_logout(ctx):
    u = ctx["doc"]
    db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()}})
    r = requests.get(f"{API}/auth/me", headers=H(u))
    assert r.status_code == 401 and "inactivit" in r.json()["detail"]
    db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": (datetime.now(timezone.utc) - timedelta(hours=11)).isoformat()}})
    assert requests.get(f"{API}/auth/me", headers=H(u)).status_code == 200


# Admin AI write endpoints require step-up
def test_admin_ai_requires_step_up(ctx):
    r = requests.put(f"{API}/admin/ai/settings", headers=H(ctx["adm"]), json={"enabled": True, "default_quota": 30})
    assert r.status_code == 403 and r.json()["detail"] == "STEP_UP_REQUIRED"
    r = requests.put(f"{API}/admin/ai/doctors/{ctx['did']}", headers=H(ctx["adm"]), json={"enabled": True})
    assert r.status_code == 403


# Per-doctor custom quota 0 should mean 0 (UI allows min=0) - currently falls back to default
def test_custom_quota_zero_semantics(ctx):
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": True, "default_quota": 50}}, upsert=True)
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai": {"enabled": True, "quota": 0}}})
    me = requests.get(f"{API}/ai/me", headers=H(ctx["diallo"])).json()
    assert me["quota"] == 0, f"quota 0 falls back to default: {me}"


# DLR webhook lives under /api/v1/notifications
def test_dlr_webhook_path():
    assert requests.post(f"{API}/v1/notifications/webhook/sms-dlr", json={}).status_code == 401
