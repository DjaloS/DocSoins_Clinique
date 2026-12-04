"""Tests de sécurité : lien de soin, admin sans contenu médical, appareils de confiance, action sensible, assistant IA.
Lancer : cd /app/backend && python -m pytest tests/test_security_phase2.py -v -p no:xdist
"""
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone

import pyotp
import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token, hash_password  # noqa: E402
from security import encrypt_data, decrypt_data  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
NOW = lambda: datetime.now(timezone.utc)  # noqa: E731
START = NOW().isoformat()


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


def code_for(u):
    db.users.update_one({"_id": u["_id"]}, {"$unset": {"mfa_last_counter": ""}})
    return pyotp.TOTP(decrypt_data(db.users.find_one({"_id": u["_id"]})["mfa_secret"])).now()


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    doc_profile = db.doctors.find_one({"user_id": str(doc["_id"])})
    adm = next(u for u in db.users.find({"role": "admin", "mfa_enabled": True}) if db.admin_users.find_one({"user_id": str(u["_id"]), "is_active": True}))
    pid = db.users.insert_one({"email": f"test_patient_{uuid.uuid4().hex[:6]}@example.com", "name": "TEST Patient", "role": "patient",
                               "token_version": 0, "birth_date": "1990-01-01"}).inserted_id
    secret = pyotp.random_base32()
    tdoc = db.users.insert_one({"email": f"test_doc_{uuid.uuid4().hex[:6]}@example.com", "name": "TEST Doc", "role": "doctor",
                                "password_hash": hash_password("TestPass123!"), "mfa_enabled": True, "mfa_secret": encrypt_data(secret),
                                "token_version": 0}).inserted_id
    saved_sig = doc_profile.get("signature_png")
    yield {"doc": doc, "did": doc_profile["id"], "adm": adm, "pat": db.users.find_one({"_id": pid}), "tdoc": db.users.find_one({"_id": tdoc})}
    db.users.delete_many({"_id": {"$in": [pid, tdoc]}})
    for c in ("record_shares", "emergency_access", "record_access_log"):
        db[c].delete_many({"patient_id": str(pid)})
    db.trusted_devices.delete_many({"user_id": str(tdoc)})
    db.login_attempts.delete_many({"email": {"$regex": "^test_doc_"}})
    db.doctors.update_one({"id": doc_profile["id"]}, {"$set": {"signature_png": saved_sig}, "$unset": {"ai": ""}})
    db.ai_settings.delete_many({})
    db.ai_usage.delete_many({"at": {"$gte": START}})
    db.ai_settings_log.delete_many({"at": {"$gte": START}})
    db.users.update_many({"_id": {"$in": [doc["_id"], adm["_id"]]}}, {"$unset": {"step_up_until": "", "ai_terms_accepted_at": ""}})


# ---------------- 1. Lien de soin ----------------
def test_doctor_without_link_is_refused(ctx):
    pid = str(ctx["pat"]["_id"])
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).status_code == 403
    assert requests.get(f"{API}/prescriptions/patient/{pid}", headers=H(ctx["doc"])).status_code == 403
    assert requests.put(f"{API}/records", headers=H(ctx["doc"]), json={"patient_id": pid}).status_code == 403


def test_doctor_with_appointment_can_read(ctx):
    p = db.users.find_one({"email": "patient@keneya.gn"})
    assert db.appointments.find_one({"doctor_id": ctx["did"], "patient_id": str(p["_id"])})
    assert requests.get(f"{API}/records/{p['_id']}", headers=H(ctx["doc"])).status_code == 200


def test_patient_share_then_revoke(ctx):
    pid, hp = str(ctx["pat"]["_id"]), H(ctx["pat"])
    assert requests.post(f"{API}/care/shares", headers=hp, json={"doctor_id": ctx["did"]}).status_code == 200
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).status_code == 200
    assert requests.delete(f"{API}/care/shares/{ctx['did']}", headers=hp).status_code == 200
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).status_code == 403


def test_emergency_access_24h_logged_and_expires(ctx):
    pid = str(ctx["pat"]["_id"])
    assert requests.post(f"{API}/care/emergency", headers=H(ctx["doc"]), json={"patient_id": pid, "reason": "court"}).status_code == 422
    r = requests.post(f"{API}/care/emergency", headers=H(ctx["doc"]), json={"patient_id": pid, "reason": "Patient inconscient aux urgences"})
    assert r.status_code == 200
    assert r.json()["expires_at"] > (NOW() + timedelta(hours=23)).isoformat()
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).status_code == 200
    log = requests.get(f"{API}/care/access-log", headers=H(ctx["pat"])).json()["items"]
    assert any(l["basis"] == "emergency" and "inconscient" in l["reason"] for l in log)
    db.emergency_access.update_many({"patient_id": pid}, {"$set": {"expires_at": (NOW() - timedelta(minutes=1)).isoformat()}})
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).status_code == 403


def test_admin_has_no_medical_content(ctx):
    p = db.users.find_one({"email": "patient@keneya.gn"})
    h = H(ctx["adm"])
    assert requests.get(f"{API}/records/{p['_id']}", headers=h).status_code == 403
    assert requests.get(f"{API}/prescriptions/patient/{p['_id']}", headers=h).status_code == 403
    assert requests.post(f"{API}/records/note", headers=h, json={"patient_id": str(p["_id"]), "note": "x"}).status_code == 403
    rx = db.prescriptions.find_one({"patient_id": str(p["_id"])})
    if rx:
        assert requests.get(f"{API}/prescriptions/{rx['id']}/document", headers=h).status_code == 403


# ---------------- 2. Double authentification ----------------
# Connexion testée en processus (anti-bot Cloudflare neutralisé uniquement dans ce test).
@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    import auth as auth_mod

    async def _ok(*_a, **_k):
        return None
    auth_mod.verify_turnstile = _ok
    from server import app
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def _login(client, ctx, trust=None, pwd="TestPass123!"):
    client.cookies.clear()
    headers = {"Cookie": f"gd_trust={trust}"} if trust else {}
    return client.post("/api/auth/login", headers=headers, json={"email": ctx["tdoc"]["email"], "password": pwd, "turnstile_token": "x"})


def _trusted_cookie(client, ctx):
    r = _login(client, ctx)
    assert r.status_code == 200 and r.json()["mfa_required"]
    v = client.post("/api/auth/mfa/verify", json={"mfa_token": r.json()["mfa_token"], "code": code_for(ctx["tdoc"]), "trust_device": True})
    assert v.status_code == 200
    return v.cookies.get("gd_trust")


def test_mfa_trusted_device_new_device_and_expiry(client, ctx):
    trust = _trusted_cookie(client, ctx)
    assert trust
    r = _login(client, ctx, trust)
    assert "mfa_required" not in r.json(), "appareil de confiance : mot de passe seul"
    r = _login(client, ctx)
    assert r.json()["mfa_required"], "nouvel appareil : code demandé"
    db.trusted_devices.update_many({"user_id": str(ctx["tdoc"]["_id"])}, {"$set": {"expires_at": (NOW() - timedelta(seconds=1)).isoformat()}})
    r = _login(client, ctx, trust)
    assert r.json()["mfa_required"], "après 30 jours : code demandé"


def test_mfa_remove_device_and_password_change(client, ctx):
    trust = _trusted_cookie(client, ctx)
    dev = db.trusted_devices.find_one({"user_id": str(ctx["tdoc"]["_id"]), "token_hash": hashlib.sha256(trust.encode()).hexdigest()})
    assert requests.delete(f"{API}/auth/devices/{dev['id']}", headers=H(ctx["tdoc"])).status_code == 200
    r = _login(client, ctx, trust)
    assert r.json()["mfa_required"], "appareil retiré : code demandé"
    trust = _trusted_cookie(client, ctx)
    raw = uuid.uuid4().hex
    db.password_reset_tokens.insert_one({"token_hash": hashlib.sha256(raw.encode()).hexdigest(), "user_id": str(ctx["tdoc"]["_id"]),
                                         "email": ctx["tdoc"]["email"], "expires_at": (NOW() + timedelta(hours=1)).isoformat(), "used": False})
    assert requests.post(f"{API}/auth/reset-password", json={"token": raw, "password": "NewPass456!Zz"}).status_code == 200
    r = _login(client, ctx, trust, "NewPass456!Zz")
    assert r.json()["mfa_required"], "après changement de mot de passe : code demandé"
    db.users.update_one({"_id": ctx["tdoc"]["_id"]}, {"$set": {"password_hash": hash_password("TestPass123!")}})


def test_mfa_after_5_failed_passwords(client, ctx):
    trust = _trusted_cookie(client, ctx)
    for _ in range(5):
        _login(client, ctx, trust, "mauvais")
    db.login_attempts.delete_many({"email": ctx["tdoc"]["email"]})
    r = _login(client, ctx, trust)
    assert r.json()["mfa_required"], "après 5 échecs : code demandé"


def test_sensitive_action_requires_code(ctx):
    sig = {"data_url": "data:image/png;base64,iVBORw0KGgo="}
    r = requests.put(f"{API}/doctors/me/signature", headers=H(ctx["doc"]), json=sig)
    assert r.status_code == 403 and r.json()["detail"] == "STEP_UP_REQUIRED"
    assert requests.post(f"{API}/auth/step-up", headers=H(ctx["doc"]), json={"code": "000000"}).status_code == 401
    assert requests.post(f"{API}/auth/step-up", headers=H(ctx["doc"]), json={"code": code_for(ctx["doc"])}).status_code == 200
    assert requests.put(f"{API}/doctors/me/signature", headers=H(ctx["doc"]), json=sig).status_code == 200


def test_pro_session_expires_after_12h_idle(ctx):
    db.users.update_one({"_id": ctx["tdoc"]["_id"]}, {"$set": {"last_seen_at": (NOW() - timedelta(hours=13)).isoformat()}})
    assert requests.get(f"{API}/auth/me", headers=H(ctx["tdoc"])).status_code == 401
    db.users.update_one({"_id": ctx["tdoc"]["_id"]}, {"$unset": {"last_seen_at": ""}})


# ---------------- 3. Assistant IA ----------------
def _transcribe(ctx):
    return requests.post(f"{API}/drugs/transcribe", headers=H(ctx["doc"]), files={"file": ("a.webm", b"x", "audio/webm")})


def test_ai_global_switch_off_blocks_everyone(ctx):
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": False}}, upsert=True)
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai.enabled": True}})
    assert requests.get(f"{API}/ai/me", headers=H(ctx["doc"])).json() == {"available": False}
    assert _transcribe(ctx).status_code == 403


def test_ai_doctor_disabled_direct_api(ctx):
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": True}}, upsert=True)
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai.enabled": False}})
    r = _transcribe(ctx)
    assert r.status_code == 403 and "non activé" in r.json()["detail"]


def test_ai_terms_then_quota_80_and_100(ctx):
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai.enabled": True, "ai.quota": 5}})
    db.ai_usage.delete_many({"doctor_user_id": str(ctx["doc"]["_id"])})
    assert _transcribe(ctx).json()["detail"] == "AI_TERMS_REQUIRED"
    requests.post(f"{API}/ai/accept-terms", headers=H(ctx["doc"]))
    rows = [{"doctor_user_id": str(ctx["doc"]["_id"]), "doctor_id": ctx["did"], "doctor_name": "TEST", "kind": "dictee",
             "at": NOW().isoformat(), "day": NOW().strftime("%Y-%m-%d"), "month": NOW().strftime("%Y-%m"), "est_credits": 0.05} for _ in range(4)]
    db.ai_usage.insert_many(rows)
    me = requests.get(f"{API}/ai/me", headers=H(ctx["doc"])).json()
    assert me["used"] == 4 and me["warning"] and not me["paused"]
    db.ai_usage.insert_one({**rows[0], "_id": ObjectId()})
    me = requests.get(f"{API}/ai/me", headers=H(ctx["doc"])).json()
    assert me["paused"]
    r = _transcribe(ctx)
    assert r.status_code == 429 and r.json()["detail"] == "Quota mensuel atteint. Contactez l'administrateur pour l'augmenter."


def test_ai_bulk_activation_requires_code_and_is_logged(ctx):
    h = H(ctx["adm"])
    db.users.update_one({"_id": ctx["adm"]["_id"]}, {"$unset": {"step_up_until": ""}})
    body = {"doctor_ids": [ctx["did"]], "enabled": False}
    r = requests.post(f"{API}/admin/ai/doctors/bulk", headers=h, json=body)
    assert r.status_code == 403 and r.json()["detail"] == "STEP_UP_REQUIRED"
    assert requests.post(f"{API}/auth/step-up", headers=h, json={"code": code_for(ctx["adm"])}).status_code == 200
    assert requests.post(f"{API}/admin/ai/doctors/bulk", headers=h, json=body).status_code == 200
    assert requests.post(f"{API}/admin/ai/doctors/bulk", headers=h, json={**body, "enabled": True}).status_code == 200
    items = requests.get(f"{API}/admin/ai/doctors", headers=h, params={"ai": "on"}).json()["items"]
    assert any(d["id"] == ctx["did"] for d in items)
    log = requests.get(f"{API}/admin/ai/settings-log", headers=h).json()["items"]
    assert {"enable", "disable"} <= {l["action"] for l in log if l["doctor_id"] == ctx["did"]}
    act = requests.get(f"{API}/admin/ai/activity", headers=h).json()["items"]
    assert all(set(a) <= {"at", "doctor_name", "kind", "kind_label"} for a in act)
