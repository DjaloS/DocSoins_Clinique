# Iteration 82: demo-mode gating, old admin JWT rejection, visibility banner API, delivery open receipt (doctor only).
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ST = json.load(open("/tmp/iter82_state.json"))
PWD = os.environ.get("SEED_USER_PASSWORD")


def tok(role):
    out = subprocess.run([sys.executable, "tests/test_accounts.py", "token", role], cwd="/app/backend", capture_output=True, text=True).stdout.strip()
    return out.splitlines()[-1]


def S(role):
    s = requests.Session()
    s.cookies.set("access_token", tok(role))
    return s


# --- Demo mode / security
class TestDemo:
    def test_config_demo_preview(self):
        r = requests.get(f"{BASE}/api/config/demo")
        assert r.status_code == 200 and r.json()["enabled"] and len(r.json()["accounts"]) == 3

    def test_config_demo_prod_origin(self):
        r = requests.get(f"{BASE}/api/config/demo", headers={"Origin": "https://docsoins.com"})
        assert r.status_code == 404

    def test_demo_login_prod_origin_refused(self):
        r = requests.post(f"{BASE}/api/auth/login", json={"email": "dr.diallo@keneya.gn", "password": PWD}, headers={"Origin": "https://docsoins.com"})
        assert r.status_code in (403, 404), r.text

    def test_demo_login_preview_ok(self):
        for e in ("dr.diallo@keneya.gn", "secretariat@keneya.gn", "patient@keneya.gn"):
            r = requests.post(f"{BASE}/api/auth/login", json={"email": e, "password": PWD})
            assert r.status_code == 200, (e, r.text)
            assert not r.json().get("mfa_required")

    def test_demo_enabled_unit(self, monkeypatch):
        import demo
        monkeypatch.delenv("DEMO_MODE", raising=False)
        assert demo.demo_enabled(None) is False
        monkeypatch.setenv("DEMO_MODE", "true")
        assert demo.demo_enabled(None) is True
        monkeypatch.setenv("FRONTEND_URL", "https://docsoins.com")
        assert demo.demo_enabled(None) is False

    def test_old_admin_token_rejected(self):
        old = json.load(open("/tmp/iter75_state.json"))["tokens"]["admin"]["access_token"]
        s = requests.Session()
        s.cookies.set("access_token", old)
        r = s.get(f"{BASE}/api/auth/me")
        assert r.status_code == 401, r.text
        r2 = requests.get(f"{BASE}/api/auth/me", headers={"Authorization": f"Bearer {old}"})
        assert r2.status_code == 401


# --- Visibility banner API
class TestVisibility:
    def test_demo_doctor(self):
        s = requests.Session()
        assert s.post(f"{BASE}/api/auth/login", json={"email": "dr.diallo@keneya.gn", "password": PWD}).status_code == 200
        d = s.get(f"{BASE}/api/doctors/visibility/me").json()
        assert d["demo"] is True and d["missing"] == [] and d["visible"] is False

    def test_test_doctor_missing_keys(self):
        d = S("doctor").get(f"{BASE}/api/doctors/visibility/me").json()
        assert d["demo"] is False
        keys = {m["key"] for m in d["missing"]}
        assert keys <= {"photo", "specialty", "address", "fee", "slots", "onmg", "verified", "suspended"}
        for m in d["missing"]:
            if m["key"] in ("photo", "specialty", "address", "onmg"):
                assert m["link"] == "/medecin?v=cabinet&s=profil"
        print(d)

    def test_unset_photo_onmg_listed(self):
        s = S("doctor")  # token before unsetting (test_accounts.py token re-runs setup)
        orig = db.doctors.find_one({"id": "TEST-doctor"}, {"_id": 0, "photo_url": 1, "onmg_number": 1})
        try:
            db.doctors.update_one({"id": "TEST-doctor"}, {"$unset": {"photo_url": "", "onmg_number": ""}})
            d = s.get(f"{BASE}/api/doctors/visibility/me").json()
            keys = [m["key"] for m in d["missing"]]
            assert "photo" in keys and "onmg" in keys
        finally:
            if orig:
                db.doctors.update_one({"id": "TEST-doctor"}, {"$set": orig})


# --- Delivery open receipt
class TestReceipt:
    def test_send_and_status(self):
        doc = S("doctor")
        aid = ST["done"]
        o = doc.get(f"{BASE}/api/deliveries/appointment/{aid}")
        assert o.status_code == 200, o.text
        docs = [x["id"] for x in o.json()["documents"]]
        chans = [c["id"] for c in o.json()["channels"] if c["available"]]
        r = doc.post(f"{BASE}/api/deliveries/appointment/{aid}", json={"documents": docs, "channels": chans[:1] or ["portal"]})
        assert r.status_code == 200, f"SEND failed {r.status_code} {r.text[:200]}"
        h = doc.get(f"{BASE}/api/deliveries/appointment/{aid}").json()["history"]
        assert h and all(x["open_status"] in ("opened", "not_opened", "expired") for x in h)
        assert h[0]["open_status"] == "not_opened" and "expires_at" in h[0]

    def test_secretary_no_receipt_keys(self):
        h = S("secretary").get(f"{BASE}/api/deliveries/appointment/{ST['done']}")
        assert h.status_code == 200
        for x in h.json()["history"]:
            assert not ({"opened_at", "expires_at", "open_status"} & set(x))

    def test_opened_and_expired(self):
        import hashlib, uuid
        TK = "TESTTOKEN82" + uuid.uuid4().hex
        aid = ST["done"]
        doc = S("doctor")
        h = doc.get(f"{BASE}/api/deliveries/appointment/{aid}").json()["history"]
        assert h, "no history"
        # opened via shared link: set known token/code on first, then open
        dl = h[0]["id"]
        db.deliveries.update_one({"id": dl}, {"$set": {"token_hash": hashlib.sha256(TK.encode()).hexdigest(), "code_hash": hashlib.sha256(b"123456").hexdigest()}})
        r = requests.post(f"{BASE}/api/deliveries/shared/{TK}", json={"code": "123456"})
        assert r.status_code == 200, r.text
        h = {x["id"]: x for x in doc.get(f"{BASE}/api/deliveries/appointment/{aid}").json()["history"]}
        assert h[dl]["open_status"] == "opened" and h[dl]["opened_at"]

    def test_expired_and_resend(self):
        aid = ST["done"]
        doc = S("doctor")
        o = doc.get(f"{BASE}/api/deliveries/appointment/{aid}").json()
        docs = [x["id"] for x in o["documents"]]
        r = doc.post(f"{BASE}/api/deliveries/appointment/{aid}", json={"documents": docs, "channels": ["portal"]})
        assert r.status_code == 200, r.text
        h = doc.get(f"{BASE}/api/deliveries/appointment/{aid}").json()["history"]
        dl = next(x["id"] for x in h if x["open_status"] == "not_opened")
        db.deliveries.update_one({"id": dl}, {"$set": {"expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
        h = {x["id"]: x for x in doc.get(f"{BASE}/api/deliveries/appointment/{aid}").json()["history"]}
        assert h[dl]["open_status"] == "expired"
        rs = doc.post(f"{BASE}/api/deliveries/{dl}/resend")
        assert rs.status_code == 200, rs.text
        assert rs.json()["resent_of"] == dl
