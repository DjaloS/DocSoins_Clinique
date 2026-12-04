# Iteration 36: NimbaSoins Phase 1 — slots from now, public directory/KYB, certified reviews, notify channel, waitlist, expiry cron
import asyncio
import os
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/backend/.env')
load_dotenv('/app/frontend/.env')
sys.path.insert(0, '/app/backend')
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]

DOCTOR_EMAIL = "dr.diallo@keneya.gn"
PATIENT_EMAIL = "patient@keneya.gn"
MARIAMA = "0c485e68-b77c-40e5-8703-c0270393a379"
SOW = "34799e44-6262-4e18-91ee-767fdaae205b"
COMPLETED_APPT = "c6a399ab-b288-4172-93ec-c8c7165a742f"
CONFIRMED_APPT = "324d131b-df87-454e-b71f-bccff3446afe"
MFA_FIELDS = {"mfa_enabled": "", "mfa_secret": "", "mfa_secret_pending": "", "mfa_last_counter": ""}
STATE = {}


def _user(email):
    return db.users.find_one({"email": email})


def _hdr(u):
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module", autouse=True)
def setup_env():
    doc = _user(DOCTOR_EMAIL)
    pat = _user(PATIENT_EMAIL)
    STATE["pat_notify"] = pat.get("notify_channel", "__missing__")
    STATE["pat_phone"] = pat.get("phone")
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"mfa_enabled": True}})
    admin_id = db.users.insert_one({"email": "test_iter36_admin@keneya.gn", "name": "TEST Admin36", "role": "admin",
                                    "mfa_enabled": True, "token_version": 0}).inserted_id
    db.admin_users.insert_one({"user_id": str(admin_id), "id": str(admin_id), "email": "test_iter36_admin@keneya.gn",
                               "role": "ADMIN_STAFF", "is_active": True})
    p2 = db.users.insert_one({"email": "test_iter36_p2@keneya.gn", "name": "TEST Patient Deux", "role": "patient",
                              "phone": "+224620999936", "birth_date": "1991-01-01", "token_version": 0}).inserted_id
    pre_subs = [x["user_id"] for x in db.subscriptions.find({}, {"user_id": 1})]
    yield
    # cleanup
    db.reviews.delete_many({"appointment_id": COMPLETED_APPT})
    db.reviews.delete_many({"id": {"$in": STATE.get("review_ids", [])}})
    db.appointments.update_one({"id": COMPLETED_APPT}, {"$unset": {"reviewed": ""}})
    for did in (MARIAMA, SOW):
        db.doctors.update_one({"id": did}, {"$set": {"rating_avg": None, "review_count": 0}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": MFA_FIELDS})
    if STATE["pat_notify"] == "__missing__":
        db.users.update_one({"_id": pat["_id"]}, {"$unset": {"notify_channel": ""}})
    else:
        db.users.update_one({"_id": pat["_id"]}, {"$set": {"notify_channel": STATE["pat_notify"]}})
    db.users.update_one({"_id": pat["_id"]}, {"$set": {"phone": STATE["pat_phone"], "name": pat.get("name"), "birth_date": pat.get("birth_date")}})
    db.admin_users.delete_many({"user_id": str(admin_id)})
    db.waitlist.delete_many({"patient_id": str(p2)})
    db.users.delete_many({"_id": {"$in": [admin_id, p2]}})
    if STATE.get("test_appt"):
        db.appointments.delete_one({"id": STATE["test_appt"]})
    if STATE.get("test_slot"):
        db.slots.update_one({"id": STATE["test_slot"]}, {"$set": {"is_booked": False}, "$unset": {"waitlist_notified": ""}})
    db.subscriptions.delete_many({"user_id": {"$nin": pre_subs}})


def admin_h():
    return _hdr(_user("test_iter36_admin@keneya.gn"))


def doc_h():
    return _hdr(_user(DOCTOR_EMAIL))


def pat_h():
    return _hdr(_user(PATIENT_EMAIL))


# ---------- 1.1 Slots from now ----------
class TestSlots:
    def test_no_past_slots_max_14_days(self):
        now = datetime.now(timezone.utc)
        today, hhmm = now.date().isoformat(), now.strftime("%H:%M")
        for did in (MARIAMA, SOW):
            r = requests.get(f"{BASE_URL}/api/slots", params={"doctor_id": did})
            assert r.status_code == 200
            items = r.json()["items"]
            assert items, f"no slots for {did}"
            for s in items:
                assert s["date"] >= today
                if s["date"] == today:
                    assert s["start_time"] > hhmm
                assert s["is_booked"] is False
            assert len({s["date"] for s in items}) <= 14
            assert "_id" not in items[0]

    def test_past_date_empty(self):
        r = requests.get(f"{BASE_URL}/api/slots", params={"doctor_id": MARIAMA, "date": "2026-10-01"})
        assert r.status_code == 200 and r.json()["items"] == []

    def test_today_elapsed_hidden(self):
        today = datetime.now(timezone.utc).date().isoformat()
        r = requests.get(f"{BASE_URL}/api/slots", params={"doctor_id": MARIAMA, "date": today})
        hhmm = datetime.now(timezone.utc).strftime("%H:%M")
        assert all(s["start_time"] > hhmm for s in r.json()["items"])


# ---------- 1.2 Public directory + KYB ----------
class TestDirectory:
    def test_only_complete_verified(self):
        r = requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50})
        assert r.status_code == 200
        data = r.json()
        STATE["dir_total"] = data["total"]
        assert data["total"] == 8, data["total"]
        ids = [d["id"] for d in data["items"]]
        assert "d36bfcc8-afc4-466a-97b5-a54c490b3297" not in ids  # incomplete doctor (no photo / fee 0)
        for d in data["items"]:
            assert d["is_verified_by_admin"] and d["consultation_fee_gnf"] > 0 and d["photo_url"]
            assert "rating" not in d
            assert d.get("review_count", 0) == 0

    def test_fee_zero_hides(self):
        orig = db.doctors.find_one({"id": SOW})["consultation_fee_gnf"]
        db.doctors.update_one({"id": SOW}, {"$set": {"consultation_fee_gnf": 0}})
        try:
            ids = [d["id"] for d in requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50}).json()["items"]]
            assert SOW not in ids
            assert requests.get(f"{BASE_URL}/api/doctors/{SOW}").status_code == 404
        finally:
            db.doctors.update_one({"id": SOW}, {"$set": {"consultation_fee_gnf": orig}})
        assert requests.get(f"{BASE_URL}/api/doctors/{SOW}").status_code == 200

    def test_photo_removed_hides(self):
        orig = db.doctors.find_one({"id": SOW})["photo_url"]
        db.doctors.update_one({"id": SOW}, {"$set": {"photo_url": ""}})
        try:
            assert requests.get(f"{BASE_URL}/api/doctors/{SOW}").status_code == 404
        finally:
            db.doctors.update_one({"id": SOW}, {"$set": {"photo_url": orig}})

    def test_kyb_console(self):
        r = requests.get(f"{BASE_URL}/api/admin/kyb", headers=admin_h())
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        by = {d["id"]: d for d in items}
        assert by[MARIAMA]["kyb_status"] == "VALIDATED" and by[MARIAMA]["missing"] == []
        inc = by["d36bfcc8-afc4-466a-97b5-a54c490b3297"]
        assert "photo" in inc["missing"] and "tarif" in inc["missing"]
        assert "_id" not in items[0] and "signature_png" not in items[0]

    def test_kyb_non_admin_forbidden(self):
        assert requests.get(f"{BASE_URL}/api/admin/kyb", headers=pat_h()).status_code == 403

    def test_suspend_and_reactivate(self):
        doc_user = _user(DOCTOR_EMAIL)
        h_before = _hdr(doc_user)
        r = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": True}, headers=admin_h())
        try:
            assert r.status_code == 200 and r.json()["kyb_status"] == "SUSPENDED"
            assert db.doctors.find_one({"id": MARIAMA})["status"] == "SUSPENDED"
            assert _user(DOCTOR_EMAIL)["account_status"] == "SUSPENDED"
            assert requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").status_code == 404
            ids = [d["id"] for d in requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50}).json()["items"]]
            assert MARIAMA not in ids
            # old token invalid (token_version bumped) and new token blocked
            assert requests.get(f"{BASE_URL}/api/auth/me", headers=h_before).status_code == 401
            assert requests.get(f"{BASE_URL}/api/auth/me", headers=doc_h()).status_code == 403
            k = {d["id"]: d for d in requests.get(f"{BASE_URL}/api/admin/kyb", headers=admin_h()).json()["items"]}
            assert k[MARIAMA]["kyb_status"] == "SUSPENDED"
        finally:
            r2 = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": False}, headers=admin_h())
        assert r2.status_code == 200 and r2.json()["kyb_status"] == "VALIDATED"
        assert _user(DOCTOR_EMAIL)["account_status"] == "ACTIVE"
        assert requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").status_code == 200
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=doc_h()).status_code == 200

    def test_suspend_404(self):
        r = requests.post(f"{BASE_URL}/api/admin/doctors/nope/suspend", json={"suspended": True}, headers=admin_h())
        assert r.status_code == 404


# ---------- 1.3 Certified reviews ----------
class TestReviews:
    def test_rating_validation(self):
        for v in (0, 6):
            r = requests.post(f"{BASE_URL}/api/reviews", json={"appointment_id": COMPLETED_APPT, "rating": v}, headers=pat_h())
            assert r.status_code == 422

    def test_non_completed_403(self):
        r = requests.post(f"{BASE_URL}/api/reviews", json={"appointment_id": CONFIRMED_APPT, "rating": 5}, headers=pat_h())
        assert r.status_code == 403

    def test_other_patient_404(self):
        r = requests.post(f"{BASE_URL}/api/reviews", json={"appointment_id": COMPLETED_APPT, "rating": 5},
                          headers=_hdr(_user("test_iter36_p2@keneya.gn")))
        assert r.status_code == 404

    def test_doctor_cannot_review(self):
        r = requests.post(f"{BASE_URL}/api/reviews", json={"appointment_id": COMPLETED_APPT, "rating": 5}, headers=doc_h())
        assert r.status_code == 403

    def test_create_review_and_duplicate(self):
        r = requests.post(f"{BASE_URL}/api/reviews", json={"appointment_id": COMPLETED_APPT, "rating": 5, "comment": "TEST_ Très bien"},
                          headers=pat_h())
        assert r.status_code == 200, r.text
        rv = r.json()
        assert rv["rating"] == 5 and "patient_id" not in rv and rv["doctor_id"] == MARIAMA
        STATE["review_id"] = rv["id"]
        r2 = requests.post(f"{BASE_URL}/api/reviews", json={"appointment_id": COMPLETED_APPT, "rating": 4}, headers=pat_h())
        assert r2.status_code == 409
        d = requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").json()
        assert d["review_count"] == 1 and d["rating_avg"] == 5.0
        assert db.appointments.find_one({"id": COMPLETED_APPT})["reviewed"] is True

    def test_public_list_no_patient_id(self):
        items = requests.get(f"{BASE_URL}/api/reviews/doctor/{MARIAMA}").json()["items"]
        assert len(items) == 1 and "patient_id" not in items[0] and "_id" not in items[0]
        assert items[0]["patient_name"] == "Aboubacar S."

    def test_doctor_reply(self):
        rid = STATE["review_id"]
        r = requests.post(f"{BASE_URL}/api/reviews/{rid}/reply", json={"reply": "TEST_ Merci beaucoup"}, headers=doc_h())
        assert r.status_code == 200, r.text
        items = requests.get(f"{BASE_URL}/api/reviews/doctor/{MARIAMA}").json()["items"]
        assert items[0]["reply"] == "TEST_ Merci beaucoup"
        mine = requests.get(f"{BASE_URL}/api/reviews/mine-as-doctor", headers=doc_h())
        assert mine.status_code == 200 and any(x["id"] == rid for x in mine.json()["items"])

    def test_reply_other_doctor_review_404(self):
        # foreign review belonging to Dr Sow
        fid = "TEST_" + str(uuid.uuid4())
        db.reviews.insert_one({"id": fid, "appointment_id": "TEST_appt_" + fid, "doctor_id": SOW, "patient_id": "x", "rating": 3,
                               "hidden": False, "created_at": datetime.now(timezone.utc).isoformat()})
        STATE.setdefault("review_ids", []).append(fid)
        r = requests.post(f"{BASE_URL}/api/reviews/{fid}/reply", json={"reply": "Pas à moi"}, headers=doc_h())
        assert r.status_code == 404

    def test_admin_hide(self):
        rid = STATE["review_id"]
        assert requests.patch(f"{BASE_URL}/api/admin/reviews/{rid}", json={"hidden": True}, headers=pat_h()).status_code == 403
        al = requests.get(f"{BASE_URL}/api/admin/reviews", headers=admin_h())
        assert al.status_code == 200 and any(x["id"] == rid and x["doctor_name"] for x in al.json()["items"])
        r = requests.patch(f"{BASE_URL}/api/admin/reviews/{rid}", json={"hidden": True}, headers=admin_h())
        assert r.status_code == 200
        assert requests.get(f"{BASE_URL}/api/reviews/doctor/{MARIAMA}").json()["items"] == []
        d = requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").json()
        assert d["review_count"] == 0 and d["rating_avg"] is None
        r = requests.patch(f"{BASE_URL}/api/admin/reviews/{rid}", json={"hidden": False}, headers=admin_h())
        assert requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").json()["review_count"] == 1
        assert requests.patch(f"{BASE_URL}/api/admin/reviews/nope", json={"hidden": True}, headers=admin_h()).status_code == 404


# ---------- 1.4 Notify channel ----------
class TestNotifyChannel:
    def test_default_and_patch(self):
        me = requests.get(f"{BASE_URL}/api/auth/me", headers=pat_h()).json()
        assert me["notify_channel"] in ("WHATSAPP", None), me["notify_channel"]
        STATE["default_channel"] = me["notify_channel"]
        base = {"name": me["name"], "phone": me["phone"], "birth_date": me.get("birth_date")}
        r = requests.patch(f"{BASE_URL}/api/auth/me", json={**base, "notify_channel": "SMS"}, headers=pat_h())
        assert r.status_code == 200 and r.json()["notify_channel"] == "SMS"
        r = requests.patch(f"{BASE_URL}/api/auth/me", json=base, headers=pat_h())
        assert r.status_code == 200 and r.json()["notify_channel"] == "SMS"
        assert requests.patch(f"{BASE_URL}/api/auth/me", json={**base, "notify_channel": "PIGEON"}, headers=pat_h()).status_code == 422

    def test_patch_name_only_keeps_phone(self):
        """Partial PATCH (only name + channel) should not wipe phone / birth_date."""
        me = requests.get(f"{BASE_URL}/api/auth/me", headers=pat_h()).json()
        r = requests.patch(f"{BASE_URL}/api/auth/me", json={"name": me["name"], "notify_channel": "EMAIL"}, headers=pat_h())
        assert r.status_code == 200
        after = r.json()
        # restore regardless
        db.users.update_one({"email": PATIENT_EMAIL}, {"$set": {"phone": STATE["pat_phone"], "birth_date": me.get("birth_date")}})
        assert after.get("phone") == me["phone"], f"phone wiped: {after.get('phone')}"


# ---------- Waitlist broadcast ----------
class TestWaitlist:
    def test_cancel_triggers_waitlist_notify(self):
        p2 = _user("test_iter36_p2@keneya.gn")
        r = requests.post(f"{BASE_URL}/api/waitlist", json={"doctor_id": SOW}, headers=_hdr(p2))
        assert r.status_code == 200, r.text
        target = (datetime.now(timezone.utc) + timedelta(days=5)).date().isoformat()
        slot = db.slots.find_one({"doctor_id": SOW, "is_booked": False, "date": {"$gte": target}}, sort=[("date", 1)])
        assert slot
        pat = _user(PATIENT_EMAIL)
        aid = "TEST_" + str(uuid.uuid4())
        STATE["test_appt"], STATE["test_slot"] = aid, slot["id"]
        db.slots.update_one({"id": slot["id"]}, {"$set": {"is_booked": True}})
        db.appointments.insert_one({"id": aid, "patient_id": str(pat["_id"]), "patient_name": pat["name"], "doctor_id": SOW,
                                    "doctor_name": "Dr. Ibrahima Sow", "slot_id": slot["id"], "date": slot["date"],
                                    "start_time": slot["start_time"], "end_time": slot.get("end_time"), "status": "CONFIRMED",
                                    "mode": "IN_PERSON", "created_at": datetime.now(timezone.utc).isoformat()})
        r = requests.post(f"{BASE_URL}/api/appointments/{aid}/cancel", headers=pat_h())
        assert r.status_code == 200, r.text
        for _ in range(10):
            time.sleep(1)
            s = db.slots.find_one({"id": slot["id"]})
            if "waitlist_notified" in s:
                break
        assert s["is_booked"] is False
        assert s.get("waitlist_notified") == 1, s.get("waitlist_notified")


# ---------- Subscription expiry reminder ----------
class TestExpiryReminder:
    def test_send_expiry_reminders_once(self):
        from motor.motor_asyncio import AsyncIOMotorClient  # noqa
        doc = _user(DOCTOR_EMAIL)
        uid = str(doc["_id"])
        db.subscriptions.delete_many({"user_id": uid})
        exp = (datetime.now(timezone.utc) + timedelta(days=2.5)).isoformat()
        db.subscriptions.insert_one({"user_id": uid, "status": "ACTIVE", "plan_name": "TEST", "expires_at": exp,
                                     "started_at": datetime.now(timezone.utc).isoformat()})
        import subprocess
        code = ("import asyncio,sys;sys.path.insert(0,'/app/backend');from dotenv import load_dotenv;load_dotenv('/app/backend/.env');"
                "from routers.cron import send_expiry_reminders\nasync def m():\n print(await send_expiry_reminders());print(await send_expiry_reminders())\nasyncio.run(m())")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd="/app/backend", timeout=60)
        lines = [line for line in out.stdout.strip().splitlines() if line.strip()]
        try:
            assert lines[-2:] == ["1", "0"], out.stdout + out.stderr
            assert db.subscriptions.find_one({"user_id": uid})["reminder_sent_for"] == exp
        finally:
            db.subscriptions.delete_many({"user_id": uid})
