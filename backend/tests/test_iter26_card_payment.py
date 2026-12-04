"""Iteration 26 — CARD / Diaspora payment, tactile payment cards, trust bar.

Backend scope:
 (1) POST /api/billing/push-ussd method=CARD without phone → 200, provider=SIMULATED,
     reference starts with 'CB-', ussd_code is null; invoice becomes SUCCESSFUL (or FAILED ~10%)
     after simulated callback and journal.total_card increments.
 (2) ORANGE_MONEY without phone → 400 (guinea_local).
 (3) Invalid method → 400.
 (4) GET /api/billing/journal returns total_card and total_gnf includes it.
 (5) GET /api/billing/monthly-report payload has 'card' per day and in totals.
 (6) Online-pay accepts CARD (flags enabled, VIDEO slot).
"""
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].strip().rstrip("/")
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
    assert d, "doctor not found for logged-in user"
    return d["id"]


@pytest.fixture(scope="module")
def patient_id(patient_h):
    return patient_h.get(f"{API}/auth/me").json()["id"]


def _today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _future_slot(doctor_id, mode="IN_PERSON", days=3):
    future = (datetime.utcnow() + timedelta(days=days)).strftime("%Y-%m-%d")
    slot_id = f"TEST_slot_{uuid.uuid4().hex[:10]}"
    DB.slots.insert_one({
        "id": slot_id, "doctor_id": doctor_id, "date": future,
        "start_time": "10:30", "end_time": "11:00",
        "is_booked": False, "mode": mode,
    })
    return slot_id


# --------------------- (1) push-ussd CARD without phone ---------------------
class TestCardPushUssd:
    def test_card_without_phone_200_and_journal_increment(self, sec_h, doctor_id, patient_id):
        slot_id = _future_slot(doctor_id)
        appt = None
        inv_id = None
        try:
            r = sec_h.post(f"{API}/appointments/staff-book", json={
                "slot_id": slot_id, "patient_id": patient_id,
                "mode": "IN_PERSON", "reason": "TEST card push"})
            assert r.status_code == 200, r.text
            appt = r.json()
            amount = appt.get("fee_gnf", 1000)

            r = sec_h.post(f"{API}/billing/push-ussd", json={
                "doctor_id": doctor_id, "amount_gnf": amount,
                "method": "CARD",  # no phone sent
                "patient_name": "TEST_card26 " + uuid.uuid4().hex[:4],
                "patient_id": patient_id, "appointment_id": appt["id"]})
            assert r.status_code == 200, f"CARD without phone should be 200, got {r.status_code}: {r.text}"
            inv = r.json()
            inv_id = inv["id"]
            assert inv["status"] == "PENDING"
            assert inv.get("provider") == "SIMULATED", f"provider={inv.get('provider')}"
            assert inv["reference"].startswith("CB-"), f"ref={inv['reference']}"
            assert inv.get("ussd_code") in (None, ""), f"ussd_code={inv.get('ussd_code')!r}"
            assert inv["method"] == "CARD"

            # Snapshot journal.total_card BEFORE callback resolves
            j_before = sec_h.get(f"{API}/billing/journal", params={"doctor_id": doctor_id}).json()
            before_card = j_before.get("total_card", 0)

            # Wait up to 15s for simulated callback (6s + buffer)
            final = None
            for _ in range(30):
                time.sleep(0.6)
                final = DB.invoices.find_one({"id": inv_id})
                if final and final["status"] in ("SUCCESSFUL", "FAILED"):
                    break
            assert final["status"] in ("SUCCESSFUL", "FAILED"), f"final={final['status']}"

            if final["status"] == "SUCCESSFUL":
                j_after = sec_h.get(f"{API}/billing/journal", params={"doctor_id": doctor_id}).json()
                assert j_after["total_card"] == before_card + amount, (
                    f"total_card not incremented: before={before_card} after={j_after['total_card']} amount={amount}")
                # total_gnf includes card
                assert j_after["total_gnf"] >= j_after["total_card"]
                assert j_after["total_gnf"] == (
                    j_after.get("total_cash", 0) + j_after.get("total_orange_money", 0)
                    + j_after.get("total_mtn_momo", 0) + j_after.get("total_card", 0))
                # Decrement journal to leave data clean (preview data per main agent)
                DB.daily_cash_journals.update_one(
                    {"doctor_id": doctor_id, "date": _today()},
                    {"$inc": {"total_card": -amount, "count": -1}})
            # else FAILED → journal not affected; nothing to roll back.
        finally:
            DB.slots.delete_one({"id": slot_id})
            if inv_id:
                DB.invoices.delete_many({"id": inv_id})
            if appt:
                DB.appointments.delete_one({"id": appt["id"]})

    def test_orange_money_without_phone_400(self, sec_h, doctor_id):
        r = sec_h.post(f"{API}/billing/push-ussd", json={
            "doctor_id": doctor_id, "amount_gnf": 10000, "method": "ORANGE_MONEY",
            "patient_name": "TEST_om_nophone"})
        assert r.status_code == 400, f"expected 400 got {r.status_code}: {r.text}"

    def test_invalid_method_400(self, sec_h, doctor_id):
        r = sec_h.post(f"{API}/billing/push-ussd", json={
            "doctor_id": doctor_id, "amount_gnf": 10000, "method": "BITCOIN",
            "phone": "620000003", "patient_name": "TEST_badmethod"})
        assert r.status_code == 400


# --------------------- (4) /journal payload shape ---------------------
class TestJournalCardField:
    def test_journal_contains_total_card_and_total_gnf(self, sec_h, doctor_id):
        r = sec_h.get(f"{API}/billing/journal", params={"doctor_id": doctor_id})
        assert r.status_code == 200
        j = r.json()
        for k in ("total_cash", "total_orange_money", "total_mtn_momo", "total_card", "total_gnf", "count", "status"):
            assert k in j, f"missing key {k} in journal payload"
        assert j["total_gnf"] == (
            j["total_cash"] + j["total_orange_money"] + j["total_mtn_momo"] + j["total_card"])


# --------------------- (5) /monthly-report has card ---------------------
class TestMonthlyReportCard:
    def test_monthly_report_card_field(self, sec_h, doctor_id):
        month = _today()[:7]
        r = sec_h.get(f"{API}/billing/monthly-report", params={"doctor_id": doctor_id, "month": month})
        assert r.status_code == 200, r.text
        data = r.json()
        assert "totals" in data and "card" in data["totals"]
        assert "days" in data
        for d in data["days"]:
            assert "card" in d, f"day entry missing 'card': {d}"


# --------------------- (6) online-pay accepts CARD ---------------------
class TestOnlinePayCard:
    def test_online_pay_card(self, admin_h, doctor_h, patient_h, doctor_id, patient_id):
        # Snapshot & enable flags
        settings = admin_h.get(f"{API}/admin/settings").json()
        orig_vid = settings.get("video_teleconsultation_enabled", False)
        orig_pay = settings.get("online_payment_enabled", False)
        admin_h.patch(f"{API}/admin/settings",
                      json={"video_teleconsultation_enabled": True, "online_payment_enabled": True})

        # Doctor telemed flag
        orig_doc = DB.doctors.find_one({"id": doctor_id}, {"_id": 0})
        DB.doctors.update_one({"id": doctor_id},
                              {"$set": {"telemed_enabled": True, "is_telemed_approved": True,
                                        "telemed_active_by_user": True,
                                        "telemed_fee_gnf": orig_doc.get("telemed_fee_gnf") or 10000}})
        slot_id = _future_slot(doctor_id, mode="VIDEO")
        appt_id = None
        inv_id = None
        try:
            # Patient books VIDEO slot
            r = patient_h.post(f"{API}/appointments/book", json={
                "slot_id": slot_id, "mode": "VIDEO", "reason": "TEST_online_card"})
            assert r.status_code == 200, r.text
            appt = r.json()
            appt_id = appt["id"]

            r = patient_h.post(f"{API}/billing/online-pay", json={
                "appointment_id": appt_id, "method": "CARD"})
            assert r.status_code == 200, f"online-pay CARD failed: {r.status_code} {r.text}"
            inv = r.json()
            inv_id = inv["id"]
            assert inv["method"] == "CARD"
            assert inv["status"] == "PENDING"
            assert inv.get("provider") == "SIMULATED"
            assert inv["reference"].startswith("CB-")

            # GET invoice status
            r = patient_h.get(f"{API}/billing/online-pay/{inv_id}")
            assert r.status_code == 200
            # wait for callback to resolve so cleanup is simple
            for _ in range(20):
                time.sleep(0.5)
                cur = DB.invoices.find_one({"id": inv_id})
                if cur["status"] in ("SUCCESSFUL", "FAILED"):
                    break
            # Roll back journal if SUCCESSFUL (preview data)
            if DB.invoices.find_one({"id": inv_id})["status"] == "SUCCESSFUL":
                DB.daily_cash_journals.update_one(
                    {"doctor_id": doctor_id, "date": _today()},
                    {"$inc": {"total_card": -inv["amount_gnf"], "count": -1}})
        finally:
            DB.slots.delete_one({"id": slot_id})
            if inv_id:
                DB.invoices.delete_many({"id": inv_id})
            if appt_id:
                DB.appointments.delete_one({"id": appt_id})
            # restore flags
            admin_h.patch(f"{API}/admin/settings",
                          json={"video_teleconsultation_enabled": orig_vid, "online_payment_enabled": orig_pay})
            DB.doctors.update_one({"id": doctor_id},
                                  {"$set": {"telemed_enabled": orig_doc.get("telemed_enabled", False),
                                            "is_telemed_approved": orig_doc.get("is_telemed_approved", False),
                                            "telemed_active_by_user": orig_doc.get("telemed_active_by_user", False),
                                            "telemed_fee_gnf": orig_doc.get("telemed_fee_gnf")}})
