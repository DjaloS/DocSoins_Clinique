"""Iteration 51 — Avant publication : ONMG obligatoire pour signer, lien de création admin (72 h), alerte e-mail
à chaque connexion admin, verrouillage après 5 échecs, mot de passe propriétaire désactivé.
Run: cd /app/backend && python -m pytest tests/test_iter51_avant_pub.py -o addopts="" -v -n 0
"""
import asyncio
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ONMG_MSG = "Ajoutez votre n° d'Ordre dans Mon profil pour signer."
TEST_ADMIN = "test_admin@example.com"
TEST_PATIENT_EMAIL = f"test_i51_{uuid.uuid4().hex[:6]}@example.com"
OWNER = "souleymaned441@gmail.com"


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


# ---------------- ONMG required to sign ----------------
@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    prof = db.doctors.find_one({"user_id": str(doc["_id"])})
    saved_onmg = prof.get("onmg_number")
    pid = db.users.insert_one({"email": TEST_PATIENT_EMAIL, "name": "TEST Patient I51", "role": "patient",
                               "phone": "+224620990051", "token_version": 0, "birth_date": "1990-01-01"}).inserted_id
    now = datetime.now(timezone.utc)
    db.appointments.insert_one({"id": f"test-{uuid.uuid4()}", "doctor_id": prof["id"], "doctor_name": prof["name"], "patient_id": str(pid),
                                "patient_name": "TEST Patient I51", "date": now.strftime("%Y-%m-%d"), "start_time": "00:00",
                                "status": "ARRIVED", "type": "WALK_IN", "mode": "IN_PERSON"})
    yield {"doc": doc, "prof": prof, "pid": str(pid)}
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"onmg_number": saved_onmg or "DEMO-0001"}})
    for c in ("appointments", "medical_reports", "record_access_log", "patient_records", "prescriptions"):
        db[c].delete_many({"patient_id": str(pid)})
    db.users.delete_one({"_id": pid})


def _rx(ctx):
    return requests.post(f"{API}/prescriptions", headers=H(ctx["doc"]), timeout=30, json={
        "patient_id": ctx["pid"], "patient_name": "TEST Patient I51",
        "items": [{"name": "Amoxicilline 1 g", "form": "comprimé", "unit": "comprimé", "intakes": {"morning": 1, "noon": 1, "evening": 1},
                   "meal": "pendant", "duration_days": 7, "quantity": 21}]})


def _draft(ctx):
    r = requests.post(f"{API}/reports/draft", headers=H(ctx["doc"]), timeout=60,
                      json={"patient_id": ctx["pid"], "kind": "compte_rendu", "use_ai": False, "motif": "Fièvre", "note": "TEST note"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.mark.parametrize("blank", ["", "   "])
def test_rx_and_report_blocked_without_onmg(ctx, blank):
    db.doctors.update_one({"id": ctx["prof"]["id"]}, {"$set": {"onmg_number": blank}})
    try:
        r = _rx(ctx)
        assert r.status_code == 409 and r.json()["detail"] == ONMG_MSG, r.text
        rid = _draft(ctx)
        v = requests.post(f"{API}/reports/{rid}/validate", headers=H(ctx["doc"]))
        assert v.status_code == 409 and v.json()["detail"] == ONMG_MSG, v.text
        assert db.medical_reports.find_one({"id": rid})["status"] == "DRAFT"
    finally:
        db.doctors.update_one({"id": ctx["prof"]["id"]}, {"$set": {"onmg_number": "DEMO-0001"}})


def test_rx_and_report_ok_with_onmg(ctx):
    assert db.doctors.find_one({"id": ctx["prof"]["id"]})["onmg_number"] == "DEMO-0001"
    r = _rx(ctx)
    assert r.status_code == 200, r.text
    assert r.json().get("public_code", "").startswith("ORD-") or r.json().get("id")
    rid = _draft(ctx)
    v = requests.post(f"{API}/reports/{rid}/validate", headers=H(ctx["doc"]))
    assert v.status_code == 200 and v.json()["status"] == "VALIDATED"


# ---------------- Admin setup link / login ----------------
@pytest.fixture(scope="module")
def admin():
    db.users.delete_many({"email": TEST_ADMIN})
    uid = db.users.insert_one({"email": TEST_ADMIN, "password_hash": None, "name": "TEST Admin", "role": "admin",
                               "token_version": 0, "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id
    db.admin_users.insert_one({"id": str(uid), "user_id": str(uid), "email": TEST_ADMIN, "role": "ADMIN_STAFF", "is_active": True,
                               "first_name": "TEST", "last_name": "Admin"})
    yield {"_id": uid, "email": TEST_ADMIN}
    db.users.delete_one({"_id": uid})
    db.admin_users.delete_many({"user_id": str(uid)})
    for c in ("password_reset_tokens", "password_reset_requests", "login_attempts"):
        db[c].delete_many({"email": {"$in": [TEST_ADMIN, "test_nonadmin@example.com", "test_ghost@example.com"]}})
    db.mfa_challenges.delete_many({"user_id": str(uid)})
    db.notifications.delete_many({"user_id": str(uid)})
    db.trusted_devices.delete_many({"user_id": str(uid)}) if "trusted_devices" in db.list_collection_names() else None


def test_setup_link_generic(admin):
    pat = db.users.insert_one({"email": "test_nonadmin@example.com", "role": "patient", "name": "TEST NA", "token_version": 0}).inserted_id
    try:
        res = [requests.post(f"{API}/auth/admin/setup-link", json={"email": e}) for e in (TEST_ADMIN, "test_nonadmin@example.com", "test_ghost@example.com")]
        assert all(r.status_code == 200 for r in res)
        assert res[0].json() == res[1].json() == res[2].json()
        assert "72 h" in res[0].json()["message"]
        import time
        time.sleep(3)
        tok = db.password_reset_tokens.find_one({"user_id": str(admin["_id"])})
        assert tok and len(tok["token_hash"]) == 64 and not tok["used"] and "token" not in tok
        hrs = (datetime.fromisoformat(tok["expires_at"]) - datetime.now(timezone.utc)).total_seconds() / 3600
        assert 71.5 < hrs <= 72
        assert db.password_reset_tokens.count_documents({"user_id": str(pat)}) == 0
        assert db.password_reset_tokens.count_documents({"email": "test_ghost@example.com"}) == 0
    finally:
        db.users.delete_one({"_id": pat})


def test_admin_flow_inprocess(admin):
    """reset (token connu) → login OK + alerte e-mail security → 5 échecs → 429. + propriétaire : ancien mot de passe 401."""
    import httpx
    import auth as auth_mod
    import server

    async def no_turnstile(*a, **k):
        return None

    auth_mod.verify_turnstile = no_turnstile
    raw = "TESTRAW_" + uuid.uuid4().hex
    db.password_reset_tokens.delete_many({"user_id": str(admin["_id"])})

    async def run():
        orig = auth_mod._secrets.token_urlsafe
        auth_mod._secrets.token_urlsafe = lambda n=32: raw
        try:
            await auth_mod.send_admin_setup_link(db.users.find_one({"_id": admin["_id"]}))
        finally:
            auth_mod._secrets.token_urlsafe = orig
        out = {}
        tr = httpx.ASGITransport(app=server.app)
        async with httpx.AsyncClient(transport=tr, base_url="http://t") as c:
            out["reset"] = (await c.post("/api/auth/reset-password", json={"token": raw, "password": "TestAdm1n!2026x"})).status_code
            out["reuse"] = (await c.post("/api/auth/reset-password", json={"token": raw, "password": "TestAdm1n!2026y"})).status_code
            start = datetime.now(timezone.utc).isoformat()
            r = await c.post("/api/auth/login", json={"email": TEST_ADMIN, "password": "TestAdm1n!2026x"}, headers={"user-agent": "pytest-i51"})
            out["login"] = r.status_code
            out["login_body"] = r.json()
            out["cookies"] = list(r.cookies.keys())
            await asyncio.sleep(4)
            out["alert"] = db.email_log.find_one({"kind": "security", "at": {"$gte": start}, "to": "te•••@example.com"})
            out["fails"] = [(await c.post("/api/auth/login", json={"email": TEST_ADMIN, "password": "bad"})).status_code for _ in range(5)]
            out["locked"] = (await c.post("/api/auth/login", json={"email": TEST_ADMIN, "password": "TestAdm1n!2026x"})).status_code
            out["owner"] = (await c.post("/api/auth/login", json={"email": OWNER, "password": "Keneya2026!"})).status_code
        return out

    out = asyncio.run(run())
    db.login_attempts.delete_many({"email": OWNER, "created_at": {"$gte": (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()}})
    print(out)
    assert out["reset"] == 200 and out["reuse"] == 400
    assert out["login"] == 200 and out["login_body"].get("role") == "admin", out["login_body"]
    assert "access_token" in out["cookies"]
    assert out["alert"] is not None, "no security email_log for admin login"
    assert out["fails"][:4] == [401] * 4 and out["fails"][4] in (401, 429)
    assert out["locked"] == 429
    assert out["owner"] == 401
    u = db.users.find_one({"email": OWNER})
    assert not u.get("password_hash") and not u.get("mfa_enabled")
