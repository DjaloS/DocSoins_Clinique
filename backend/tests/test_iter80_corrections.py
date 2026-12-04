# Iteration 80 – corrections: deliveries GET (date/start_time/card), send flow, notifications mine/read, mailer.deliver dedupe, demo config by host.
# Requires `python tests/iter79_ui_seed.py setup` beforehand (state /tmp/iter75_state.json). Run with -n 0.
import asyncio
import json
import os
import sys
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402
import test_accounts as TA  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ST = json.load(open("/tmp/iter75_state.json"))
CREATED_DELIVERIES = []


def sess(role):
    u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


# --- Deliveries
class TestDeliveries:
    def test_options_fields(self):
        r = sess("doctor").get(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["date"] and d["start_time"] == "08:30"
        types = {x["type"]: x for x in d["documents"]}
        assert {"rx", "report", "receipt"} <= set(types)
        assert types["rx"]["card"].startswith("Signée")
        assert types["report"]["card"] == "Signé"
        assert "GNF" in types["receipt"]["card"] and "espèces" in types["receipt"]["card"]
        ch = {c["id"]: c for c in d["channels"]}
        assert ch["portal"]["available"] and ch["portal"]["detail"] == "Toujours disponible"
        assert ch["whatsapp"]["available"] is False and ch["sms"]["available"] is False
        assert d["consultation"]["version"] == 2

    def test_secretary_only_receipt(self):
        r = sess("secretary").get(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}")
        assert r.status_code == 200
        assert [x["type"] for x in r.json()["documents"]] == ["receipt"]

    def test_send_portal_and_history(self):
        s = sess("doctor")
        docs = [x["id"] for x in s.get(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}").json()["documents"]]
        r = s.post(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}", json={"documents": docs, "channels": ["portal"]})
        assert r.status_code in (200, 201), r.text
        h = s.get(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}").json()["history"]
        assert h and h[0]["channels"][0]["channel"] == "portal"

    def test_not_completed_409(self):
        aid = f"TEST_iter80_{uuid.uuid4().hex[:6]}"
        DB.appointments.insert_one({"id": aid, "doctor_id": "TEST-doctor", "patient_id": ST["tokens"] and str(DB.users.find_one({"email": TA.ACCOUNTS["patient"][0]})["_id"]),
                                    "date": "2026-01-01", "start_time": "09:00", "status": "CONFIRMED"})
        try:
            assert sess("doctor").get(f"{BASE_URL}/api/deliveries/appointment/{aid}").status_code == 409
        finally:
            DB.appointments.delete_one({"id": aid})

    def test_patient_forbidden(self):
        assert sess("patient").get(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}").status_code == 403


# --- Notifications
class TestNotifications:
    def test_mine_and_read(self):
        s = sess("patient")
        r = s.get(f"{BASE_URL}/api/notifications/mine")
        assert r.status_code == 200, r.text
        d = r.json()
        assert "unread" in d
        assert s.post(f"{BASE_URL}/api/notifications/mine/read").status_code == 200
        assert s.get(f"{BASE_URL}/api/notifications/mine").json()["unread"] == 0

    def test_deliver_dedupe(self):
        from mailer import deliver
        import database
        u = DB.users.find_one({"email": TA.ACCOUNTS["patient"][0]})
        uid = str(u["_id"])
        title, lines = "TEST_iter80 dedupe", ["TEST_ligne unique"]

        async def run():
            # fresh motor client bound to this loop
            from motor.motor_asyncio import AsyncIOMotorClient
            database.db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
            import mailer
            mailer.db = database.db
            fake = {"_id": u["_id"], "email": "x@sans-email.guidoc"}
            await deliver(fake, "info", title, lines)
            await deliver(fake, "info", title, lines)
        try:
            asyncio.run(run())
            assert DB.notifications.count_documents({"user_id": uid, "title": title}) == 1
        finally:
            DB.notifications.delete_many({"user_id": uid, "title": title})
            DB.email_log.delete_many({"to": "x•••@sans-email.guidoc", "kind": "info"})


# --- Demo accounts gate
class TestDemo:
    def test_preview_enabled(self):
        r = requests.get(f"{BASE_URL}/api/config/demo")
        assert r.status_code == 200 and r.json()["enabled"] is True

    @pytest.mark.parametrize("hdr", [{"Origin": "https://docsoins.com"}, {"X-Forwarded-Host": "docsoins.com"}, {"Origin": "https://www.docsoins.com"}])
    def test_prod_disabled(self, hdr):
        r = requests.get(f"{BASE_URL}/api/config/demo", headers=hdr)
        assert r.status_code == 200 and r.json()["enabled"] is False, (hdr, r.text)

    def test_prod_frontend_url(self, monkeypatch):
        import demo
        monkeypatch.setenv("FRONTEND_URL", "https://guidoc.com")
        monkeypatch.setenv("DEMO_ACCOUNTS", "true")
        assert demo.demo_enabled() is False
        monkeypatch.setenv("FRONTEND_URL", "https://docsoins-preview--3xiep77t.preview.emergentagent.com")
        assert demo.demo_enabled() is True

    def test_unit_host_guidoc(self, monkeypatch):
        import demo

        class R:
            headers = {"host": "guidoc.com", "origin": "https://guidoc.com"}
        monkeypatch.setenv("FRONTEND_URL", "https://docsoins-preview--3xiep77t.preview.emergentagent.com")
        monkeypatch.setenv("DEMO_ACCOUNTS", "true")
        assert demo.demo_enabled(R()) is False

    def test_admin_unauth(self):
        assert requests.get(f"{BASE_URL}/api/auth/me").status_code == 401
