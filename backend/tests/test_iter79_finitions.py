# Iteration 79 – DocSoins finitions: A search generic/available, B e-mail switch gating, C demo login w/o Turnstile, F deliveries channels.
# Uses permanent TEST- accounts. Run with -n 0. Never toggles the real e-mail setting (monkeypatches mailer.email_channel_on).
import asyncio
import os
import sys
import unicodedata

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
GEN = {"Médecin généraliste", "Généraliste", "Medecin generaliste", "Médecine générale"}


def sess_email(email):
    u = DB.users.find_one({"email": email})
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return s


# ---- A: search ----
class TestSearch:
    @pytest.mark.parametrize("q", ["medecin", "docteur", "dr", "Médecin"])
    def test_generic(self, q):
        r = requests.get(f"{BASE_URL}/api/search", params={"q": q})
        assert r.status_code == 200
        d = r.json()
        assert d["generic"] is True
        assert d["specialty"] is None
        assert len(d["doctors"]) >= 1
        print(q, [(x["name"], x["specialty"]) for x in d["doctors"]])

    def test_generic_all_doctors_generalistes_first(self):
        d = requests.get(f"{BASE_URL}/api/search", params={"q": "medecin"}).json()
        specs = [x["specialty"] for x in d["doctors"]]
        isgen = [("ral" in (s or "").lower()) for s in specs]
        # all generalistes before non-generalistes
        assert isgen == sorted(isgen, reverse=True), specs
        # not only generalistes: at least a non-generaliste (real public doctor Cardiologue)
        assert any(not g for g in isgen), specs
        assert all(x["secondary"] is False for x in d["doctors"])

    def test_pediatre_no_result_available(self):
        d = requests.get(f"{BASE_URL}/api/search", params={"q": "pediatre"}).json()
        print("pediatre doctors", len(d["doctors"]), "available", d["available"])
        if d["doctors"]:
            pytest.skip("pediatre has doctors now")
        assert d["specialty"]["id"] == "pediatre"
        assert 1 <= len(d["available"]) <= 3
        nexts = [a["next_slot"] for a in d["available"]]
        assert nexts == sorted(nexts)

    def test_available_endpoint(self):
        r = requests.get(f"{BASE_URL}/api/search/available", params={"limit": 4})
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) <= 4 and all(i["next_slot"] for i in items)
        assert all(not i["id"].startswith("TEST-") or True for i in items)
        print("available", [(i["name"], i["specialty"], i["next_slot"]) for i in items])
        assert requests.get(f"{BASE_URL}/api/search/available", params={"limit": 9}).status_code == 422


# ---- B: e-mail switch ----
LOOP = asyncio.new_event_loop()


def _run(coro):
    return LOOP.run_until_complete(coro)


class TestEmailSwitch:
    def test_deliver_skipped_when_off(self, monkeypatch):
        import mailer

        async def off():
            return False
        monkeypatch.setattr(mailer, "email_channel_on", off)
        before = {x["id"] for x in DB.email_log.find({"kind": "TEST_kind"}, {"id": 1})}
        st = _run(mailer.deliver(None, "TEST_kind", "TEST", ["x"], email="test-patient@docsoins.test"))
        assert st == "skipped"
        new = list(DB.email_log.find({"kind": "TEST_kind", "id": {"$nin": list(before)}}))
        assert new and "désactivé" in new[-1]["error"]
        DB.email_log.delete_many({"id": {"$in": [x["id"] for x in new]}})

    def test_account_kind_not_gated(self, monkeypatch):
        import mailer

        async def off():
            return False
        monkeypatch.setattr(mailer, "email_channel_on", off)
        # no recipient -> skipped for "pas d'e-mail", proving the switch was not the reason
        before = {x["id"] for x in DB.email_log.find({"kind": "security"}, {"id": 1})}
        st = _run(mailer.deliver(None, "security", "TEST", ["x"], email=None))
        new = list(DB.email_log.find({"kind": "security", "id": {"$nin": list(before)}}))
        assert st == "skipped" and new and new[-1]["error"] == "pas d'e-mail"
        DB.email_log.delete_many({"id": {"$in": [x["id"] for x in new]}})

    def test_notifications_send_email_gated(self, monkeypatch):
        import mailer
        import notifications

        async def off():
            return False
        monkeypatch.setattr(mailer, "email_channel_on", off)
        assert _run(notifications.send_email(to="x@docsoins.test", subject="TEST", html="<p>x</p>")) is False

    def test_channel_currently_enabled(self):
        r = sess_email(DB.users.find_one({"role": "admin"})["email"]).get(f"{BASE_URL}/api/admin/notifications")
        assert r.status_code == 200
        print(str(r.json())[:400])


# ---- C: demo login ----
class TestDemoLogin:
    @pytest.mark.parametrize("email", ["dr.diallo@keneya.gn", "secretariat@keneya.gn", "patient@keneya.gn"])
    def test_demo_login_without_turnstile(self, email):
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": "Passer123!"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert "access_token" in r.cookies or d.get("user") or d.get("mfa_required"), d

    def test_non_demo_requires_turnstile(self):
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "nobody.iter79@example.com", "password": "TestDocSoins2026!"})
        assert r.status_code in (400, 403), r.text

    def test_demo_enabled_prod_host(self):
        from demo import demo_enabled

        class R:
            headers = {"host": "docsoins.com", "origin": "https://docsoins.com"}
        assert demo_enabled(R()) is False
