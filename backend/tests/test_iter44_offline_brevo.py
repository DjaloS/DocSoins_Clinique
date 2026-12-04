# Iter44: idempotency (book/cancel/cash via client_ref) + Brevo delivery webhook + admin email log
import hashlib
import hmac
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
load_dotenv(Path(__file__).resolve().parents[2] / "frontend" / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DOC_ID = "0c485e68-b77c-40e5-8703-c0270393a379"


def session_for(email):
    u = db.users.find_one({"email": email})
    if u["role"] != "patient":
        db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return s


@pytest.fixture(scope="module")
def patient():
    db.doctors.update_one({"id": DOC_ID}, {"$set": {"is_demo": False}})
    return session_for("patient@keneya.gn")


@pytest.fixture(scope="module")
def doctor():
    return session_for("dr.diallo@keneya.gn")


@pytest.fixture(scope="module")
def admin():
    return session_for(os.environ["ADMIN_EMAIL"])


def free_slot(patient, idx=0):
    r = patient.get(f"{BASE_URL}/api/slots", params={"doctor_id": DOC_ID})
    assert r.status_code == 200
    items = [s for s in r.json()["items"] if not s["is_booked"] and s["date"] >= "2026-11-03"]
    return items[idx]


# Booking idempotency
class TestBookingIdempotency:
    def test_book_twice_same_ref(self, patient):
        slot = free_slot(patient, 0)
        ref = f"TEST_{uuid.uuid4()}"
        body = {"slot_id": slot["id"], "mode": "IN_PERSON", "reason": "TEST_idem", "client_ref": ref}
        r1 = patient.post(f"{BASE_URL}/api/appointments/book", json=body)
        assert r1.status_code == 200, r1.text
        r2 = patient.post(f"{BASE_URL}/api/appointments/book", json=body)
        assert r2.status_code == 200, r2.text
        assert r1.json()["id"] == r2.json()["id"]
        assert db.appointments.count_documents({"client_ref": ref}) == 1
        # cancel twice
        aid = r1.json()["id"]
        c1 = patient.post(f"{BASE_URL}/api/appointments/{aid}/cancel")
        assert c1.status_code == 200, c1.text
        c2 = patient.post(f"{BASE_URL}/api/appointments/{aid}/cancel")
        assert c2.status_code == 200, c2.text
        assert c2.json()["status"] == "CANCELLED"
        assert db.slots.find_one({"id": slot["id"]})["is_booked"] is False

    def test_book_taken_slot_400(self, patient):
        slot = free_slot(patient, 1)
        db.slots.update_one({"id": slot["id"]}, {"$set": {"is_booked": True}})
        try:
            r = patient.post(f"{BASE_URL}/api/appointments/book",
                             json={"slot_id": slot["id"], "reason": "TEST_x", "client_ref": f"TEST_{uuid.uuid4()}"})
            assert r.status_code == 400
        finally:
            db.slots.update_one({"id": slot["id"]}, {"$set": {"is_booked": False}})


# Cash idempotency
class TestCashIdempotency:
    def test_cash_twice(self, doctor):
        ref = f"TEST_{uuid.uuid4()}"
        body = {"doctor_id": DOC_ID, "amount_gnf": 1000, "amount_received_gnf": 1000, "patient_name": "TEST_cash", "client_ref": ref}
        r1 = doctor.post(f"{BASE_URL}/api/billing/cash", json=body)
        assert r1.status_code == 200, r1.text
        r2 = doctor.post(f"{BASE_URL}/api/billing/cash", json=body)
        assert r2.status_code == 200, r2.text
        assert r1.json()["id"] == r2.json()["id"]
        assert db.invoices.count_documents({"client_ref": ref}) == 1


# Brevo webhook + admin emails
class TestBrevo:
    token = hmac.new(os.environ["JWT_SECRET"].encode(), b"brevo-webhook", hashlib.sha256).hexdigest()[:40]

    @pytest.fixture(scope="class", autouse=True)
    def rows(self):
        h = hashlib.sha256(b"test_bounce@keneya.gn").hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        docs = [{"id": f"TEST_{i}", "at": now, "kind": "TEST", "to": "te***@keneya.gn", "status": "sent",
                 "message_id": f"<TEST_mid_{i}@x>", "error": None, "to_hash": h} for i in range(3)]
        db.email_log.insert_many(docs)
        yield
        db.email_log.delete_many({"id": {"$regex": "^TEST_"}})

    def test_wrong_token_404(self):
        r = requests.post(f"{BASE_URL}/api/notifications/brevo-webhook/wrong", json={"event": "delivered"})
        assert r.status_code == 404

    def test_hard_bounce(self):
        r = requests.post(f"{BASE_URL}/api/notifications/brevo-webhook/{self.token}",
                          json={"event": "hard_bounce", "message-id": "<TEST_mid_0@x>", "reason": "TEST_mailbox unknown"})
        assert r.status_code == 200
        row = db.email_log.find_one({"id": "TEST_0"})
        assert row["status"] == "bounced" and row["error"] == "TEST_mailbox unknown"

    def test_blocked_and_delivered_no_override(self):
        requests.post(f"{BASE_URL}/api/notifications/brevo-webhook/{self.token}",
                      json={"event": "blocked", "message-id": "<TEST_mid_1@x>"})
        assert db.email_log.find_one({"id": "TEST_1"})["status"] == "blocked"
        # delivered after a failure must not override
        requests.post(f"{BASE_URL}/api/notifications/brevo-webhook/{self.token}",
                      json={"event": "delivered", "message-id": "<TEST_mid_1@x>"})
        assert db.email_log.find_one({"id": "TEST_1"})["status"] == "blocked"
        requests.post(f"{BASE_URL}/api/notifications/brevo-webhook/{self.token}",
                      json={"event": "delivered", "message-id": "<TEST_mid_2@x>"})
        assert db.email_log.find_one({"id": "TEST_2"})["status"] == "delivered"

    def test_opened_ignored(self):
        r = requests.post(f"{BASE_URL}/api/notifications/brevo-webhook/{self.token}",
                          json={"event": "opened", "message-id": "<TEST_mid_2@x>"})
        assert r.status_code == 200
        assert db.email_log.find_one({"id": "TEST_2"})["status"] == "delivered"

    def test_admin_emails(self, admin):
        r = admin.get(f"{BASE_URL}/api/notifications/admin/emails")
        assert r.status_code == 200, r.text
        d = r.json()
        assert any(i.get("id") == "TEST_0" and i["status"] == "bounced" for i in d["items"])
        assert all("message_id" not in i and "to_hash" not in i for i in d["items"])
        rep = [x for x in d["repeated_failures"] if x["to"] == "te***@keneya.gn"]
        assert rep and rep[0]["count"] == 2

    def test_admin_emails_forbidden_for_patient(self, patient):
        r = patient.get(f"{BASE_URL}/api/notifications/admin/emails")
        assert r.status_code == 403
