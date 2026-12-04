"""Backend tests for iteration 24: Nimba DLR webhook, SMS status, phone-fix,
   doctor agenda from_date, past-slot booking → PAST status, RESCHEDULED exclusion."""
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL")
            or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0]).rstrip("/")
API = f"{BASE_URL}/api"
NIMBA_TOKEN = "k_dRzym9yZUu37qChSIb3QJG-pMGhAJmr77AOf1-6sc"
MONGO = MongoClient("mongodb://localhost:27017")
DB = MONGO["keneya_sante_guinee"]

ADMIN = ("souleymaned441@gmail.com", "Keneya2026!")
DOCTOR = ("dr.diallo@keneya.gn", "Passer123!")
SECRETARY = ("secretariat@keneya.gn", "Passer123!")
PATIENT = ("patient@keneya.gn", "Passer123!")


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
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
    r = doctor_h.get(f"{API}/auth/me"); r.raise_for_status()
    uid = r.json()["id"]
    d = DB.doctors.find_one({"user_id": uid}, {"id": 1})
    return d["id"]


@pytest.fixture(scope="module")
def patient_id(patient_h):
    r = patient_h.get(f"{API}/auth/me"); r.raise_for_status()
    return r.json()["id"]


# ---------------- (A) DLR webhook ----------------
class TestDLRWebhook:
    def test_bad_token_returns_401(self):
        r = requests.post(f"{API}/v1/notifications/webhook/nimba-dlr?token=WRONG",
                          json={"messageid": "abc", "status": "DELIVERED"})
        assert r.status_code == 401

    def test_no_token_returns_401(self):
        r = requests.post(f"{API}/v1/notifications/webhook/nimba-dlr",
                          json={"messageid": "abc", "status": "DELIVERED"})
        assert r.status_code == 401

    def test_missing_id_returns_400(self):
        r = requests.post(f"{API}/v1/notifications/webhook/nimba-dlr?token={NIMBA_TOKEN}",
                          json={"status": "DELIVERED"})
        assert r.status_code == 400

    def test_delivered_updates_appointment_json(self, doctor_id):
        msg_id = f"TEST_msg_{uuid.uuid4().hex[:10]}"
        appt_id = f"TEST_appt_{uuid.uuid4().hex[:10]}"
        DB.appointments.insert_one({
            "id": appt_id, "doctor_id": doctor_id, "patient_id": "x",
            "date": "2026-10-07", "start_time": "09:00", "status": "CONFIRMED",
            "sms_message_id": msg_id, "sms_status": "PENDING",
        })
        try:
            r = requests.post(f"{API}/v1/notifications/webhook/nimba-dlr?token={NIMBA_TOKEN}",
                              json={"messageid": msg_id, "status": "DELIVRD"})
            assert r.status_code == 200
            body = r.json()
            assert body["sms_status"] == "DELIVERED"
            assert body["updated"] == 1
            got = DB.appointments.find_one({"id": appt_id})
            assert got["sms_status"] == "DELIVERED"
            assert got.get("sms_status_at")
        finally:
            DB.appointments.delete_one({"id": appt_id})

    def test_undelivered_form_encoded_and_header_token(self, doctor_id):
        msg_id = f"TEST_msg_{uuid.uuid4().hex[:10]}"
        appt_id = f"TEST_appt_{uuid.uuid4().hex[:10]}"
        DB.appointments.insert_one({
            "id": appt_id, "doctor_id": doctor_id, "patient_id": "x",
            "date": "2026-10-07", "start_time": "09:00", "status": "CONFIRMED",
            "sms_message_id": msg_id, "sms_status": "PENDING",
        })
        try:
            # form-encoded + header token (and alt keys message_id / state)
            r = requests.post(
                f"{API}/v1/notifications/webhook/nimba-dlr",
                data={"message_id": msg_id, "state": "FAILED"},
                headers={"x-webhook-token": NIMBA_TOKEN,
                         "Content-Type": "application/x-www-form-urlencoded"},
            )
            assert r.status_code == 200, r.text
            assert r.json()["sms_status"] == "UNDELIVERED"
            assert DB.appointments.find_one({"id": appt_id})["sms_status"] == "UNDELIVERED"
        finally:
            DB.appointments.delete_one({"id": appt_id})

    def test_expired_normalization(self, doctor_id):
        msg_id = f"TEST_msg_{uuid.uuid4().hex[:10]}"
        appt_id = f"TEST_appt_{uuid.uuid4().hex[:10]}"
        DB.appointments.insert_one({
            "id": appt_id, "doctor_id": doctor_id, "patient_id": "x",
            "date": "2026-10-07", "start_time": "09:00", "status": "CONFIRMED",
            "sms_message_id": msg_id, "sms_status": "PENDING",
        })
        try:
            r = requests.post(f"{API}/v1/notifications/webhook/nimba-dlr?token={NIMBA_TOKEN}",
                              json={"id": msg_id, "status": "EXPIRED"})
            assert r.status_code == 200
            assert r.json()["sms_status"] == "EXPIRED"
            assert DB.appointments.find_one({"id": appt_id})["sms_status"] == "EXPIRED"
        finally:
            DB.appointments.delete_one({"id": appt_id})


# ---------------- (A2) SIMULATED on cash payment ----------------
class TestCashSmsSimulated:
    def test_cash_payment_sets_simulated_status(self, sec_h, doctor_id, patient_id, patient_h):
        # Pick a free future slot
        future = (datetime.utcnow() + timedelta(days=5)).strftime("%Y-%m-%d")
        slot_id = f"TEST_slot_{uuid.uuid4().hex[:10]}"
        DB.slots.insert_one({
            "id": slot_id, "doctor_id": doctor_id, "date": future,
            "start_time": "10:00", "end_time": "10:30", "is_booked": False,
            "mode": "IN_PERSON",
        })
        try:
            # Secretary staff-books it
            r = sec_h.post(f"{API}/appointments/staff-book",
                              json={"slot_id": slot_id, "patient_id": patient_id,
                                    "mode": "IN_PERSON", "reason": "TEST cash sms"})
            assert r.status_code == 200, r.text
            appt = r.json()
            # Secretary pays cash
            r = sec_h.post(f"{API}/billing/cash", json={
                "doctor_id": doctor_id, "amount_gnf": appt.get("fee_gnf", 1000),
                "amount_received_gnf": appt.get("fee_gnf", 1000),
                "patient_name": appt["patient_name"], "patient_id": patient_id,
                "appointment_id": appt["id"],
            })
            assert r.status_code == 200, r.text
            # SMS triggered as background task → poll
            for _ in range(10):
                stored = DB.appointments.find_one({"id": appt["id"]})
                if stored.get("sms_status"):
                    break
                time.sleep(0.5)
            assert stored["sms_status"] == "SIMULATED", f"got {stored.get('sms_status')}"
            # cleanup
            DB.invoices.delete_many({"appointment_id": appt["id"]})
            DB.appointments.delete_one({"id": appt["id"]})
        finally:
            DB.slots.delete_one({"id": slot_id})


# ---------------- (A3) Phone correction endpoint ----------------
class TestPhoneCorrection:
    def test_invalid_phone_400(self, sec_h, patient_id):
        r = sec_h.patch(f"{API}/patients/{patient_id}/phone",
                           json={"phone": "123"})
        assert r.status_code == 400

    def test_patient_outside_cabinet_403(self, sec_h):
        # Create a stray patient (no appts) → 403 since no appt in cabinet
        stray = {
            "_id": __import__("bson").ObjectId(),
            "email": f"TEST_stray_{uuid.uuid4().hex[:8]}@test.local",
            "name": "TEST Stray", "role": "patient", "phone": "+224620000099",
            "birth_date": "1990-01-01", "token_version": 0,
        }
        DB.users.insert_one(stray)
        try:
            r = sec_h.patch(f"{API}/patients/{str(stray['_id'])}/phone", json={"phone": "620111222"})
            assert r.status_code == 403
        finally:
            DB.users.delete_one({"_id": stray["_id"]})

    def test_valid_phone_updates_and_resets_future_sms(self, sec_h, patient_id, doctor_id):
        orig = DB.users.find_one({"_id": __import__("bson").ObjectId(patient_id)}, {"phone": 1})["phone"]
        # Seed a future appt with sms_status + sms_message_id
        future = (datetime.utcnow() + timedelta(days=10)).strftime("%Y-%m-%d")
        appt_id = f"TEST_appt_{uuid.uuid4().hex[:10]}"
        DB.appointments.insert_one({
            "id": appt_id, "doctor_id": doctor_id, "patient_id": patient_id,
            "date": future, "start_time": "11:00", "status": "CONFIRMED",
            "sms_message_id": "oldid", "sms_status": "UNDELIVERED",
            "patient_phone": orig,
        })
        try:
            r = sec_h.patch(f"{API}/patients/{patient_id}/phone",
                               json={"phone": "620000003"})
            assert r.status_code == 200, r.text
            assert r.json()["phone"] == "+224620000003"
            got = DB.appointments.find_one({"id": appt_id})
            assert "sms_status" not in got
            assert "sms_message_id" not in got
            assert got["patient_phone"] == "+224620000003"
        finally:
            DB.appointments.delete_one({"id": appt_id})
            DB.users.update_one({"_id": __import__("bson").ObjectId(patient_id)},
                                {"$set": {"phone": orig}})


# ---------------- (C) Agenda scoping / RESCHEDULED exclusion / from_date ----------------
class TestDoctorAgenda:
    def test_rescheduled_excluded_and_from_date(self, doctor_h, doctor_id):
        past = "2020-01-01"
        future = (datetime.utcnow() + timedelta(days=30)).strftime("%Y-%m-%d")
        a1 = f"TEST_appt_{uuid.uuid4().hex[:8]}"
        a2 = f"TEST_appt_{uuid.uuid4().hex[:8]}"
        a3 = f"TEST_appt_{uuid.uuid4().hex[:8]}"
        DB.appointments.insert_many([
            {"id": a1, "doctor_id": doctor_id, "patient_id": "x", "patient_name": "TEST Resched",
             "date": future, "start_time": "09:00", "status": "RESCHEDULED"},
            {"id": a2, "doctor_id": doctor_id, "patient_id": "x", "patient_name": "TEST Future",
             "date": future, "start_time": "10:00", "status": "CONFIRMED"},
            {"id": a3, "doctor_id": doctor_id, "patient_id": "x", "patient_name": "TEST Past",
             "date": past, "start_time": "10:00", "status": "PAST"},
        ])
        try:
            r = doctor_h.get(f"{API}/appointments/doctor"); r.raise_for_status()
            ids = {a["id"]: a for a in r.json()["items"]}
            assert a1 not in ids, "RESCHEDULED must be excluded"
            assert a2 in ids
            assert a3 in ids
            # from_date filter
            r2 = doctor_h.get(f"{API}/appointments/doctor", params={"from_date": future})
            r2.raise_for_status()
            ids2 = {a["id"] for a in r2.json()["items"]}
            assert a2 in ids2 and a3 not in ids2
        finally:
            DB.appointments.delete_many({"id": {"$in": [a1, a2, a3]}})

    def test_secretary_foreign_doctor_403(self, sec_h):
        # Pick a doctor NOT in secretary's clinic
        sec_user = DB.users.find_one({"email": SECRETARY[0]}, {"clinic_id": 1})
        foreign = DB.doctors.find_one({"clinic_id": {"$ne": sec_user.get("clinic_id")}}, {"id": 1})
        if not foreign:
            pytest.skip("No foreign doctor in DB to test cabinet scoping")
        r = sec_h.get(f"{API}/appointments/doctor", params={"doctor_id": foreign["id"]})
        assert r.status_code == 403


# ---------------- (D) Past slot booking → status PAST ----------------
class TestPastSlotBooking:
    def test_staff_booking_past_slot_creates_PAST(self, sec_h, doctor_id, patient_id):
        # Create a slot today in the past
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        slot_id = f"TEST_slot_{uuid.uuid4().hex[:10]}"
        DB.slots.insert_one({
            "id": slot_id, "doctor_id": doctor_id, "date": "2020-01-01",
            "start_time": "08:00", "end_time": "08:30", "is_booked": False,
            "mode": "IN_PERSON",
        })
        try:
            r = sec_h.post(f"{API}/appointments/staff-book", json={
                "slot_id": slot_id, "patient_id": patient_id,
                "mode": "IN_PERSON", "reason": "TEST past slot",
            })
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "PAST"
            DB.appointments.delete_one({"id": r.json()["id"]})
        finally:
            DB.slots.delete_one({"id": slot_id})
