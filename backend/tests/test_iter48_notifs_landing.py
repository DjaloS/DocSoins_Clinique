# Iteration 48 — admin notifications, public config, popular searches, store links / payment methods, booking block, verify
import json
import os
import subprocess

import pytest
import requests
from pymongo import MongoClient

BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].rstrip("/")
DOC_ID = "d6347612-2ebc-40d7-9ffa-14bc92d5a583"

subprocess.run(["python", "/app/backend/tests/mint_tokens.py"], check=True, cwd="/app/backend")
TOK = json.load(open("/tmp/tokens.json"))
mdb = MongoClient("mongodb://localhost:27017")["keneya_sante_guinee"]


def S(role):
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {TOK[role]}"
    return s


DEFAULT_CH = {"email": {"enabled": True, "provider": "Brevo", "daily_quota": 300},
              "sms": {"enabled": False, "provider": "", "daily_quota": 100},
              "whatsapp": {"enabled": False, "provider": "", "daily_quota": 100}}
DEFAULT_US = {"confirmation": True, "reminder": True, "cancellation": True, "documents": True}


# --- Public config & popular searches ---
class TestPublic:
    def test_config(self):
        d = requests.get(f"{BASE_URL}/api/config").json()
        for k in ("payment_methods_active", "app_store_url", "play_store_url", "reminder_channels"):
            assert k in d, k
        assert d["reminder_channels"] == ["email"]
        assert d["payment_methods_active"].get("CASH") is True

    def test_popular_searches(self):
        r = requests.get(f"{BASE_URL}/api/doctors/popular-searches")
        assert r.status_code == 200
        items = r.json()["items"]
        assert isinstance(items, list)
        for it in items:
            assert it["specialty"] and it["district"] and it["count"] >= 1

    def test_doctors_q_filter(self):
        r = requests.get(f"{BASE_URL}/api/doctors", params={"specialty": "Médecine Générale"})
        assert r.status_code == 200

    def test_verify_unknown(self):
        r = requests.get(f"{BASE_URL}/api/prescriptions/verify/ZZZZ-UNKNOWN-0000")
        assert r.status_code in (200, 404)
        if r.status_code == 200:
            assert r.json().get("valid") is False


# --- Admin notifications ---
class TestNotif:
    def test_get_state(self):
        r = S("admin").get(f"{BASE_URL}/api/admin/notifications")
        assert r.status_code == 200, r.text
        d = r.json()
        assert set(d["channels"]) == {"email", "sms", "whatsapp"}
        assert d["channels"]["email"]["enabled"] is True and d["channels"]["sms"]["enabled"] is False
        assert d["channels"]["sms"]["secret_name"] == "SMS_PROVIDER_API_KEY"
        assert d["channels"]["email"]["secret_name"] == "BREVO_API_KEY"
        assert isinstance(d["doctors"], list) and all("_id" not in x for x in d["doctors"])

    def test_forbidden_for_doctor(self):
        assert S("doctor").get(f"{BASE_URL}/api/admin/notifications").status_code == 403

    def test_enable_sms_without_key_409(self):
        ch = json.loads(json.dumps(DEFAULT_CH)); ch["sms"]["enabled"] = True
        r = S("admin").put(f"{BASE_URL}/api/admin/notifications", json={"channels": ch, "usages": DEFAULT_US})
        assert r.status_code == 409 and "SMS_PROVIDER_API_KEY" in r.json()["detail"]

    def test_unknown_channel_400(self):
        r = S("admin").put(f"{BASE_URL}/api/admin/notifications", json={"channels": {**DEFAULT_CH, "fax": {"enabled": False}}, "usages": DEFAULT_US})
        assert r.status_code == 400

    def test_usage_persist_and_restore(self):
        s = S("admin")
        try:
            r = s.put(f"{BASE_URL}/api/admin/notifications", json={"channels": {**DEFAULT_CH, "email": {**DEFAULT_CH["email"], "daily_quota": 250}}, "usages": {**DEFAULT_US, "reminder": False}})
            assert r.status_code == 200, r.text
            g = s.get(f"{BASE_URL}/api/admin/notifications").json()
            assert g["usages"]["reminder"] is False and g["channels"]["email"]["daily_quota"] == 250
        finally:
            assert s.put(f"{BASE_URL}/api/admin/notifications", json={"channels": DEFAULT_CH, "usages": DEFAULT_US}).status_code == 200

    def test_email_off_hides_reminder_channel(self):
        s = S("admin")
        try:
            s.put(f"{BASE_URL}/api/admin/notifications", json={"channels": {**DEFAULT_CH, "email": {**DEFAULT_CH["email"], "enabled": False}}, "usages": DEFAULT_US})
            assert requests.get(f"{BASE_URL}/api/config").json()["reminder_channels"] == []
        finally:
            s.put(f"{BASE_URL}/api/admin/notifications", json={"channels": DEFAULT_CH, "usages": DEFAULT_US})
        assert requests.get(f"{BASE_URL}/api/config").json()["reminder_channels"] == ["email"]

    def test_doctor_switch(self):
        s = S("admin")
        try:
            assert s.patch(f"{BASE_URL}/api/admin/notifications/doctors/{DOC_ID}", json={"enabled": False}).status_code == 200
            g = s.get(f"{BASE_URL}/api/admin/notifications").json()
            assert next(x for x in g["doctors"] if x["id"] == DOC_ID).get("notif_disabled") is True
        finally:
            s.patch(f"{BASE_URL}/api/admin/notifications/doctors/{DOC_ID}", json={"enabled": True})
        assert mdb.doctors.find_one({"id": DOC_ID})["notif_disabled"] is False

    def test_test_sms_409(self):
        r = S("admin").post(f"{BASE_URL}/api/admin/notifications/test", json={"channel": "sms"})
        assert r.status_code == 409


# --- Payment methods / store links ---
class TestSettings:
    def test_store_link_must_be_https(self):
        r = S("admin").patch(f"{BASE_URL}/api/admin/settings", json={"app_store_url": "http://apps.apple.com/x"})
        assert r.status_code == 400

    def test_store_link_and_methods_roundtrip(self):
        s = S("admin")
        try:
            r = s.patch(f"{BASE_URL}/api/admin/settings", json={"app_store_url": "https://apps.apple.com/TEST", "payment_methods_active": {"CASH": True, "ORANGE_MONEY": True}})
            assert r.status_code == 200, r.text
            c = requests.get(f"{BASE_URL}/api/config").json()
            assert c["app_store_url"] == "https://apps.apple.com/TEST"
            assert c["payment_methods_active"]["ORANGE_MONEY"] is True and c["payment_methods_active"]["MTN_MOMO"] is False
        finally:
            r = s.patch(f"{BASE_URL}/api/admin/settings", json={"app_store_url": "", "play_store_url": "", "payment_methods_active": {"CASH": True}})
            assert r.status_code == 200
        c = requests.get(f"{BASE_URL}/api/config").json()
        assert c["app_store_url"] == "" and [k for k, v in c["payment_methods_active"].items() if v] == ["CASH"]


# --- Booking block for non-visible doctor ---
class TestBookingBlock:
    def test_book_hidden_doctor_403(self):
        slot = mdb.slots.find_one({"doctor_id": DOC_ID, "is_booked": {"$ne": True}, "date": {"$gte": "2026-01-25"}})
        assert slot, "no free slot"
        n_before = mdb.appointments.count_documents({"slot_id": slot["id"]})
        mdb.doctors.update_one({"id": DOC_ID}, {"$set": {"consultation_fee_gnf": 0}})
        try:
            r = S("patient").post(f"{BASE_URL}/api/appointments/book", json={"slot_id": slot["id"], "mode": "IN_PERSON", "reason": "TEST_block"})
            assert r.status_code == 403, r.text
            assert "accepte pas encore de réservation en ligne" in r.json()["detail"]
        finally:
            mdb.doctors.update_one({"id": DOC_ID}, {"$set": {"consultation_fee_gnf": 50000}})
        assert mdb.doctors.find_one({"id": DOC_ID})["consultation_fee_gnf"] == 50000
        assert mdb.appointments.count_documents({"slot_id": slot["id"]}) == n_before
        assert not mdb.slots.find_one({"id": slot["id"]}).get("is_booked")
