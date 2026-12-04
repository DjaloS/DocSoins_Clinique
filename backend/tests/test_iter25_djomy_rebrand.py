"""Iteration 25 — Djomy payments, Nimba WhatsApp/SMS notifications, NimbaSoins rebrand.

Covers:
 (A) djomy.api_key() and djomy.valid_webhook() unit level via python subprocess with env overridden
 (B) /api/billing/djomy-webhook returns 503 when Djomy not configured
 (C) Old /api/billing/lengo-webhook removed → 404
 (D) Secretary CASH → SUCCESSFUL + appt CONFIRMED, sms_status SIMULATED, sms_channel 'sms' (templates empty)
 (E) Secretary push-ussd Mobile Money (SIMULATED): invoice PENDING, provider SIMULATED, callback flips to SUCCESSFUL
 (F) Online-pay teleconsultation SIMULATED flow (flags enabled then restored)
 (G) Patient reschedule → last_notification recorded (kind='moved', has secretariat_sms)
"""
import os
import subprocess
import sys
import time
import uuid
import json
import hmac
import hashlib
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient
from bson import ObjectId

BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].strip().strip('"').rstrip("/")
API = f"{BASE_URL}/api"
MONGO = MongoClient("mongodb://localhost:27017")
DB = MONGO["keneya_sante_guinee"]

ADMIN = ("souleymaned441@gmail.com", "Keneya2026!")
DOCTOR = ("dr.diallo@keneya.gn", "Passer123!")
SECRETARY = ("secretariat@keneya.gn", "Passer123!")
PATIENT = ("patient@keneya.gn", "Passer123!")


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login failed {email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin_h(): return _login(*ADMIN)


@pytest.fixture(scope="module")
def doctor_h(): return _login(*DOCTOR)


@pytest.fixture(scope="module")
def sec_h(): return _login(*SECRETARY)


@pytest.fixture(scope="module")
def patient_h(): return _login(*PATIENT)


@pytest.fixture(scope="module")
def doctor_id(doctor_h):
    uid = doctor_h.get(f"{API}/auth/me").json()["id"]
    d = DB.doctors.find_one({"user_id": uid}, {"id": 1})
    return d["id"]


@pytest.fixture(scope="module")
def patient_id(patient_h):
    return patient_h.get(f"{API}/auth/me").json()["id"]


# ---------------- (A) Djomy unit level via subprocess ----------------
class TestDjomyUnit:
    def test_api_key_format(self):
        """X-API-KEY = clientId:HMAC-SHA256(clientId, clientSecret) hex"""
        script = (
            "import os, sys; sys.path.insert(0, '/app/backend'); "
            "os.environ['DJOMY_CLIENT_ID']='myclient'; "
            "os.environ['DJOMY_CLIENT_SECRET']='mysecret'; "
            "os.environ['DJOMY_API_URL']='https://x'; "
            "os.environ['DJOMY_WEBHOOK_SECRET']='w'; "
            "from djomy import api_key, djomy_live; "
            "print(api_key()); print(djomy_live())"
        )
        r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
        assert r.returncode == 0, r.stderr
        lines = r.stdout.strip().splitlines()
        key, live = lines[0], lines[1]
        expected = "myclient:" + hmac.new(b"mysecret", b"myclient", hashlib.sha256).hexdigest()
        assert key == expected, f"got {key!r} expected {expected!r}"
        assert live == "True"

    def test_valid_webhook_hmac(self):
        script = (
            "import os, sys; sys.path.insert(0, '/app/backend'); "
            "os.environ['DJOMY_WEBHOOK_SECRET']='topsecret'; "
            "os.environ['DJOMY_CLIENT_ID']='c'; os.environ['DJOMY_CLIENT_SECRET']='s'; "
            "os.environ['DJOMY_API_URL']='https://x'; "
            "from djomy import valid_webhook; "
            "import hmac, hashlib; "
            "body=b'{\"eventId\":\"e1\"}'; "
            "good='v1:'+hmac.new(b'topsecret', body, hashlib.sha256).hexdigest(); "
            "print(valid_webhook(body, good)); "
            "print(valid_webhook(body, 'v1:deadbeef')); "
            "print(valid_webhook(body, '')); "
            "print(valid_webhook(body, 'v2:'+hmac.new(b'topsecret', body, hashlib.sha256).hexdigest()))"
        )
        r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
        assert r.returncode == 0, r.stderr
        out = r.stdout.strip().splitlines()
        assert out == ["True", "False", "False", "False"], out


# ---------------- (B) Live webhook endpoint not configured → 503 ----------------
class TestDjomyWebhookEndpoint:
    def test_webhook_503_when_not_configured(self):
        r = requests.post(f"{API}/billing/djomy-webhook",
                          data=b'{"eventId":"x"}',
                          headers={"content-type": "application/json",
                                   "x-webhook-signature": "v1:deadbeef"},
                          timeout=15)
        assert r.status_code == 503, f"expected 503 got {r.status_code}: {r.text}"

    def test_old_lengo_webhook_removed(self):
        r = requests.post(f"{API}/billing/lengo-webhook", json={"pay_id": "x"}, timeout=15)
        assert r.status_code == 404, f"lengo-webhook must be removed, got {r.status_code}"


# ---------------- (D) Secretary CASH flow with SMS ----------------
def _future_slot(doctor_id: str, mode: str = "IN_PERSON") -> str:
    future = (datetime.utcnow() + timedelta(days=3)).strftime("%Y-%m-%d")
    slot_id = f"TEST_slot_{uuid.uuid4().hex[:10]}"
    DB.slots.insert_one({
        "id": slot_id, "doctor_id": doctor_id, "date": future,
        "start_time": "09:30", "end_time": "10:00",
        "is_booked": False, "mode": mode,
    })
    return slot_id


class TestCashSmsSimulated:
    def test_cash_simulated_sms(self, sec_h, doctor_id, patient_id):
        slot_id = _future_slot(doctor_id)
        try:
            r = sec_h.post(f"{API}/appointments/staff-book", json={
                "slot_id": slot_id, "patient_id": patient_id,
                "mode": "IN_PERSON", "reason": "TEST cash sms rebrand"})
            assert r.status_code == 200, r.text
            appt = r.json()
            r = sec_h.post(f"{API}/billing/cash", json={
                "doctor_id": doctor_id, "amount_gnf": appt.get("fee_gnf", 1000),
                "amount_received_gnf": appt.get("fee_gnf", 1000),
                "patient_name": appt["patient_name"], "patient_id": patient_id,
                "appointment_id": appt["id"]})
            assert r.status_code == 200, r.text
            inv = r.json()
            assert inv["status"] == "SUCCESSFUL"
            # Verify appt CONFIRMED + SMS SIMULATED + channel 'sms' (no WA template configured)
            stored = None
            for _ in range(15):
                stored = DB.appointments.find_one({"id": appt["id"]})
                if stored.get("sms_status"):
                    break
                time.sleep(0.4)
            assert stored["status"] == "CONFIRMED"
            assert stored["payment_status"] == "PAID"
            assert stored["sms_status"] == "SIMULATED", stored.get("sms_status")
            assert stored.get("sms_channel") == "sms", f"channel={stored.get('sms_channel')}"
            # cleanup
            DB.invoices.delete_many({"appointment_id": appt["id"]})
            DB.appointments.delete_one({"id": appt["id"]})
        finally:
            DB.slots.delete_one({"id": slot_id})


# ---------------- (E) Push USSD Mobile Money SIMULATED ----------------
class TestPushUssdSimulated:
    def test_push_ussd_simulated_flow(self, sec_h, doctor_id, patient_id):
        slot_id = _future_slot(doctor_id)
        try:
            r = sec_h.post(f"{API}/appointments/staff-book", json={
                "slot_id": slot_id, "patient_id": patient_id,
                "mode": "IN_PERSON", "reason": "TEST push ussd"})
            assert r.status_code == 200
            appt = r.json()
            r = sec_h.post(f"{API}/billing/push-ussd", json={
                "doctor_id": doctor_id, "amount_gnf": appt.get("fee_gnf", 1000),
                "method": "ORANGE_MONEY", "phone": "620000003",
                "patient_name": appt["patient_name"], "patient_id": patient_id,
                "appointment_id": appt["id"]})
            assert r.status_code == 200, r.text
            inv = r.json()
            assert inv["status"] == "PENDING"
            assert inv.get("provider") == "SIMULATED"
            assert inv.get("ussd_code") == "*144#"
            # Wait for simulated callback (~6s) → either SUCCESSFUL or FAILED, 90% success
            final = None
            for _ in range(20):
                time.sleep(0.5)
                final = DB.invoices.find_one({"id": inv["id"]}, {"_id": 0})
                if final and final["status"] != "PENDING":
                    break
            assert final["status"] in ("SUCCESSFUL", "FAILED")
            if final["status"] == "SUCCESSFUL":
                a = DB.appointments.find_one({"id": appt["id"]})
                assert a["status"] == "CONFIRMED"
            # cleanup
            DB.invoices.delete_many({"appointment_id": appt["id"]})
            DB.appointments.delete_one({"id": appt["id"]})
        finally:
            DB.slots.delete_one({"id": slot_id})


# ---------------- (F) Online-pay teleconsultation SIMULATED (flags toggled) ----------------
class TestOnlinePaySimulated:
    def test_online_pay_simulated(self, admin_h, doctor_h, patient_h, doctor_id, patient_id):
        # Snapshot current flags
        s = admin_h.get(f"{API}/admin/settings")
        assert s.status_code == 200, s.text
        prev = s.json()
        try:
            # Enable video + online-pay
            r = admin_h.patch(f"{API}/admin/settings",
                              json={"video_teleconsultation_enabled": True,
                                    "online_payment_enabled": True})
            assert r.status_code == 200, r.text

            # Need a doctor telemed-ready: force flag directly
            DB.doctors.update_one({"id": doctor_id},
                                  {"$set": {"is_telemed_approved": True, "telemed_active_by_user": True}})

            # Create VIDEO slot and have patient book it
            future = (datetime.utcnow() + timedelta(days=5)).strftime("%Y-%m-%d")
            slot_id = f"TEST_slot_{uuid.uuid4().hex[:10]}"
            DB.slots.insert_one({
                "id": slot_id, "doctor_id": doctor_id, "date": future,
                "start_time": "14:00", "end_time": "14:30",
                "is_booked": False, "mode": "VIDEO",
            })
            try:
                br = patient_h.post(f"{API}/appointments/book", json={
                    "slot_id": slot_id, "mode": "VIDEO", "reason": "TEST online pay"})
                assert br.status_code == 200, br.text
                appt = br.json()
                # Call online-pay
                op = patient_h.post(f"{API}/billing/online-pay", json={
                    "appointment_id": appt["id"], "method": "ORANGE_MONEY",
                    "phone": "620000003"})
                assert op.status_code == 200, op.text
                inv = op.json()
                assert inv["status"] == "PENDING"
                assert inv.get("provider") == "SIMULATED"
                # SIMULATED mode: no payment_url (that is Djomy live only)
                # Patient status endpoint works
                st = patient_h.get(f"{API}/billing/online-pay/{inv['id']}")
                assert st.status_code == 200, st.text
                # cleanup appointment + invoice
                DB.invoices.delete_many({"appointment_id": appt["id"]})
                DB.appointments.delete_one({"id": appt["id"]})
            finally:
                DB.slots.delete_one({"id": slot_id})
        finally:
            # RESTORE flags & doctor
            admin_h.patch(f"{API}/admin/settings", json={
                "video_teleconsultation_enabled": bool(prev.get("video_teleconsultation_enabled")),
                "online_payment_enabled": bool(prev.get("online_payment_enabled"))})
            DB.doctors.update_one({"id": doctor_id},
                                  {"$set": {"is_telemed_approved": False, "telemed_active_by_user": False}})


# ---------------- (G) Reschedule records last_notification ----------------
class TestReschedule:
    def test_patient_reschedule_records_notification(self, patient_h, doctor_h, doctor_id, patient_id):
        # Build 2 future slots and book slot1
        future = (datetime.utcnow() + timedelta(days=7)).strftime("%Y-%m-%d")
        s1 = f"TEST_slot_{uuid.uuid4().hex[:10]}"
        s2 = f"TEST_slot_{uuid.uuid4().hex[:10]}"
        DB.slots.insert_many([
            {"id": s1, "doctor_id": doctor_id, "date": future, "start_time": "15:00",
             "end_time": "15:30", "is_booked": False, "mode": "IN_PERSON"},
            {"id": s2, "doctor_id": doctor_id, "date": future, "start_time": "16:00",
             "end_time": "16:30", "is_booked": False, "mode": "IN_PERSON"},
        ])
        appt_id = None
        try:
            br = patient_h.post(f"{API}/appointments/book", json={
                "slot_id": s1, "mode": "IN_PERSON", "reason": "TEST reschedule"})
            assert br.status_code == 200, br.text
            appt_id = br.json()["id"]
            # Patient reschedule to s2
            rr = patient_h.post(f"{API}/appointments/{appt_id}/reschedule",
                                json={"slot_id": s2})
            assert rr.status_code == 200, rr.text
            new_id = rr.json()["id"]
            # Background task writes last_notification — poll
            found = None
            for _ in range(20):
                time.sleep(0.4)
                found = DB.appointments.find_one({"id": new_id})
                if found and found.get("last_notification"):
                    break
            assert found and found.get("last_notification"), f"no last_notification: {found}"
            ln = found["last_notification"]
            assert ln.get("kind") == "moved", ln
            assert "secretariat_sms" in ln, ln
            # cleanup both appts (original RESCHEDULED + new)
            DB.appointments.delete_many({"id": {"$in": [appt_id, new_id]}})
        finally:
            DB.slots.delete_many({"id": {"$in": [s1, s2]}})


# ---------------- (H) Rebrand sanity: FastAPI health + no 'NimbaSoin ' without s in server ----------------
class TestRebrand:
    def test_no_old_brand_in_backend(self):
        import re, pathlib
        offenders = []
        for p in pathlib.Path("/app/backend").rglob("*.py"):
            if "tests" in p.parts or "__pycache__" in p.parts:
                continue
            txt = p.read_text(errors="ignore")
            # Match 'NimbaSoin' NOT followed by 's'
            if re.search(r"NimbaSoin(?!s)", txt):
                offenders.append(str(p))
        assert not offenders, f"Found 'NimbaSoin' (without s) in: {offenders}"
