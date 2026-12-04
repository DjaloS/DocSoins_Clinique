"""Run r2 API regression coverage for auth, RBAC, scheduling, DMP, prescriptions, billing and admin."""
import hashlib
import hmac
import json
import os
import time
from pathlib import Path

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
WEBHOOK_SECRET = os.environ.get("MOBILE_MONEY_WEBHOOK_SECRET")

SEED = {
    "admin": ("souleymaned441@gmail.com", "Keneya2026!"),
    "doctor": ("dr.diallo@keneya.gn", "Passer123!"),
    "secretary": ("secretariat@keneya.gn", "Passer123!"),
    "patient": ("patient@keneya.gn", "Passer123!"),
}


@pytest.fixture(scope="session")
def api():
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


def logged_in(role):
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    email, password = SEED[role]
    response = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password}, timeout=15)
    assert response.status_code == 200, response.text
    return s, response.json()


class TestAuth:
    """Auth cookies, role sessions, generic reset responses and brute-force guard."""

    def test_api_health_and_public_config(self, api):
        response = api.get(f"{BASE_URL}/api/", timeout=15)
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
        config = api.get(f"{BASE_URL}/api/config", timeout=15)
        assert config.status_code == 200
        assert config.json()["currency"] == "GNF"
        assert config.json()["video_teleconsultation_enabled"] is False
        assert config.json()["online_payment_enabled"] is False

    @pytest.mark.parametrize("role", ["admin", "doctor", "secretary", "patient"])
    def test_seed_login_me_refresh_logout(self, role):
        session, user = logged_in(role)
        assert user["role"] == role
        assert "access_token" in session.cookies and "refresh_token" in session.cookies
        # Requests exposes cookie flags through the response cookie object; login cookie must be HttpOnly.
        login_response = session.post(f"{BASE_URL}/api/auth/login", json={"email": SEED[role][0], "password": SEED[role][1]}, timeout=15)
        set_cookie = " ".join(login_response.headers.get("set-cookie", "").lower().split())
        assert "httponly" in set_cookie
        me = session.get(f"{BASE_URL}/api/auth/me", timeout=15)
        assert me.status_code == 200 and me.json()["email"] == SEED[role][0]
        refresh = session.post(f"{BASE_URL}/api/auth/refresh", timeout=15)
        assert refresh.status_code == 200 and refresh.json()["role"] == role
        logout = session.post(f"{BASE_URL}/api/auth/logout", timeout=15)
        assert logout.status_code == 200
        assert session.get(f"{BASE_URL}/api/auth/me", timeout=15).status_code == 401

    def test_register_patient_and_duplicate_rejected(self, api):
        email = f"test_r2_{int(time.time())}@example.com"
        body = {"email": email, "password": "Valid123!", "name": "TEST_r2 Patient", "phone": "+224620099999"}
        created = api.post(f"{BASE_URL}/api/auth/register", json=body, timeout=15)
        assert created.status_code == 200
        assert created.json()["role"] == "patient"
        duplicate = api.post(f"{BASE_URL}/api/auth/register", json=body, timeout=15)
        assert duplicate.status_code == 400

    def test_forgot_password_response_is_generic_for_existing_and_unknown(self, api):
        known = api.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": SEED["patient"][0]}, timeout=15)
        unknown = api.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": "not-registered-r2@example.com"}, timeout=15)
        assert known.status_code == unknown.status_code == 200
        assert known.json() == unknown.json()

    def test_brute_force_lockout_for_unknown_identifier(self, api):
        payload = {"email": f"lockout-r2-{int(time.time())}@example.com", "password": "wrong"}
        for _ in range(5):
            assert api.post(f"{BASE_URL}/api/auth/login", json=payload, timeout=15).status_code == 401
        assert api.post(f"{BASE_URL}/api/auth/login", json=payload, timeout=15).status_code == 429


class TestDirectoryAndAppointments:
    """Public doctor directory and patient booking lifecycle."""

    def test_directory_meta_filters_and_doctor_detail(self, api):
        meta = api.get(f"{BASE_URL}/api/doctors/meta", timeout=15)
        assert meta.status_code == 200 and "Cardiologie" in meta.json()["specialties"]
        listing = api.get(f"{BASE_URL}/api/doctors", params={"specialty": "Cardiologie", "district": "Dixinn", "q": "Sow", "mode": "VIDEO"}, timeout=15)
        assert listing.status_code == 200
        assert isinstance(listing.json()["items"], list)
        all_docs = api.get(f"{BASE_URL}/api/doctors", params={"limit": 50}, timeout=15)
        assert all_docs.status_code == 200 and all_docs.json()["total"] >= 1
        doctor = all_docs.json()["items"][0]
        detail = api.get(f"{BASE_URL}/api/doctors/{doctor['id']}", timeout=15)
        assert detail.status_code == 200 and detail.json()["id"] == doctor["id"]

    def test_patient_booking_in_person_video_rejection_and_views(self, api):
        patient, patient_user = logged_in("patient")
        doctor_session, _ = logged_in("doctor")
        doctors = api.get(f"{BASE_URL}/api/doctors", params={"limit": 50}, timeout=15).json()["items"]
        doctor = next(d for d in doctors if d.get("user_id"))
        slots = api.get(f"{BASE_URL}/api/slots", params={"doctor_id": doctor["id"]}, timeout=15)
        assert slots.status_code == 200 and slots.json()["items"]
        available = slots.json()["items"]
        in_person_slot = available[0]
        booked = patient.post(f"{BASE_URL}/api/appointments/book", json={"slot_id": in_person_slot["id"], "mode": "IN_PERSON", "reason": "TEST_r2 consultation"}, timeout=15)
        assert booked.status_code == 200
        appt = booked.json()
        assert appt["mode"] == "IN_PERSON" and appt["status"] == "CONFIRMED"
        mine = patient.get(f"{BASE_URL}/api/appointments/mine", timeout=15)
        assert mine.status_code == 200 and any(a["id"] == appt["id"] for a in mine.json()["items"])
        doctor_appts = doctor_session.get(f"{BASE_URL}/api/appointments/doctor", timeout=15)
        assert doctor_appts.status_code == 200 and any(a["id"] == appt["id"] for a in doctor_appts.json()["items"])
        # Video is disabled by the global default flag, so a separate free slot must reject it.
        video_slot = next(s for s in available[1:] if not s["is_booked"])
        rejected = patient.post(f"{BASE_URL}/api/appointments/book", json={"slot_id": video_slot["id"], "mode": "VIDEO"}, timeout=15)
        assert rejected.status_code == 400
        status = doctor_session.patch(f"{BASE_URL}/api/appointments/{appt['id']}/status", json={"status": "COMPLETED"}, timeout=15)
        assert status.status_code == 200 and status.json()["status"] == "COMPLETED"


class TestDmpAndPrescriptions:
    """Encrypted DMP CRUD and prescription creation/public verification."""

    def test_dmp_upsert_note_read_and_rbac(self):
        patient, patient_user = logged_in("patient")
        doctor, _ = logged_in("doctor")
        secretary, _ = logged_in("secretary")
        patient_id = patient_user["id"]
        before = patient.get(f"{BASE_URL}/api/records/{patient_id}", timeout=15)
        assert before.status_code == 200 and before.json()["encryption"] == "AES-256-GCM"
        denied = patient.put(f"{BASE_URL}/api/records", json={"patient_id": patient_id, "antecedents": "forbidden"}, timeout=15)
        assert denied.status_code == 403
        payload = {"patient_id": patient_id, "allergies": ["Pénicilline"], "antecedents": "TEST_r2 hypertension", "blood_type": "O+", "vitals": {"tension": "120/80"}}
        saved = doctor.put(f"{BASE_URL}/api/records", json=payload, timeout=15)
        assert saved.status_code == 200 and saved.json()["antecedents"] == payload["antecedents"]
        note = doctor.post(f"{BASE_URL}/api/records/note", json={"patient_id": patient_id, "note": "TEST_r2 note", "diagnosis": "Routine"}, timeout=15)
        assert note.status_code == 200 and note.json()["clinical_notes"][-1]["note"] == "TEST_r2 note"
        read_patient = patient.get(f"{BASE_URL}/api/records/{patient_id}", timeout=15)
        assert read_patient.status_code == 200 and read_patient.json()["allergies"] == ["Pénicilline"]
        assert secretary.get(f"{BASE_URL}/api/records/{patient_id}", timeout=15).status_code == 200
        # Confirm storage is ciphertext rather than plaintext, using the configured Mongo DB directly.
        try:
            from dotenv import dotenv_values
            from pymongo import MongoClient
            env = dotenv_values("/app/backend/.env")
            db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
            raw = db.patient_records.find_one({"patient_id": patient_id})
            assert raw and "encrypted_data" in raw and "TEST_r2 hypertension" not in raw["encrypted_data"]
        except ImportError:
            pytest.skip("pymongo unavailable in test runner")

    def test_prescription_drugs_create_mine_and_public_verify(self):
        doctor, _ = logged_in("doctor")
        patient, patient_user = logged_in("patient")
        drugs = patient.get(f"{BASE_URL}/api/prescriptions/drugs", timeout=15)
        assert drugs.status_code == 200 and "Paracétamol 500mg" in drugs.json()["items"]
        create = doctor.post(f"{BASE_URL}/api/prescriptions", json={"patient_id": patient_user["id"], "patient_name": patient_user["name"], "items": [{"name": "Paracétamol 500mg", "dosage": "1 comprimé", "duration": "3 jours", "instructions": "Après repas"}], "notes": "TEST_r2"}, timeout=15)
        assert create.status_code == 200
        prescription = create.json()
        assert prescription["items"][0]["name"] == "Paracétamol 500mg"
        mine = patient.get(f"{BASE_URL}/api/prescriptions/mine", timeout=15)
        assert mine.status_code == 200 and any(item["code"] == prescription["code"] for item in mine.json()["items"])
        verify = requests.get(f"{BASE_URL}/api/prescriptions/verify/{prescription['code']}", timeout=15)
        assert verify.status_code == 200 and verify.json()["valid"] is True


class TestBillingAndAdmin:
    """Cash, USSD/webhook idempotence, journal and admin feature controls."""

    def test_cash_change_journal_and_close(self, api):
        secretary, _ = logged_in("secretary")
        doctors = api.get(f"{BASE_URL}/api/doctors", params={"limit": 50}, timeout=15).json()["items"]
        doctor_id = doctors[0]["id"]
        cash = secretary.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": doctor_id, "amount_gnf": 10000, "amount_received_gnf": 15000, "patient_name": "TEST_r2 Cash"}, timeout=15)
        assert cash.status_code == 200 and cash.json()["change_gnf"] == 5000 and cash.json()["status"] == "SUCCESSFUL"
        journal = secretary.get(f"{BASE_URL}/api/billing/journal", params={"doctor_id": doctor_id}, timeout=15)
        assert journal.status_code == 200 and journal.json()["total_cash"] >= 10000
        closed = secretary.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": doctor_id}, timeout=15)
        assert closed.status_code == 200 and closed.json()["status"] == "CLOSED" and closed.json()["bordereau_number"]

    def test_ussd_webhook_signature_and_duplicate_idempotence(self, api):
        secretary, _ = logged_in("secretary")
        doctor_id = api.get(f"{BASE_URL}/api/doctors", params={"limit": 1}, timeout=15).json()["items"][0]["id"]
        push = secretary.post(f"{BASE_URL}/api/billing/push-ussd", json={"doctor_id": doctor_id, "amount_gnf": 12000, "method": "ORANGE_MONEY", "phone": "+224620099998", "patient_name": "TEST_r2 Mobile"}, timeout=15)
        assert push.status_code == 200 and push.json()["status"] == "PENDING"
        invoice = push.json()
        assert invoice["ussd_code"] == "*144#"
        raw = json.dumps({"event_id": f"test-r2-{invoice['id']}", "reference": invoice["reference"], "status": "SUCCESSFUL"}, separators=(",", ":")).encode()
        signature = hmac.new(WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        webhook = api.post(f"{BASE_URL}/api/billing/webhook", data=raw, headers={"Content-Type": "application/json", "X-Signature": signature}, timeout=15)
        assert webhook.status_code == 200 and webhook.json()["status"] == "processed"
        duplicate = api.post(f"{BASE_URL}/api/billing/webhook", data=raw, headers={"Content-Type": "application/json", "X-Signature": signature}, timeout=15)
        assert duplicate.status_code == 200 and duplicate.json()["status"] == "duplicate_ignored"
        invoice_read = secretary.get(f"{BASE_URL}/api/billing/invoices/{invoice['id']}", timeout=15)
        assert invoice_read.status_code == 200 and invoice_read.json()["status"] == "SUCCESSFUL"
        bad = api.post(f"{BASE_URL}/api/billing/webhook", data=raw, headers={"Content-Type": "application/json", "X-Signature": "bad"}, timeout=15)
        assert bad.status_code == 401

    def test_admin_settings_stats_approval_and_patient_rbac(self, api):
        admin, _ = logged_in("admin")
        patient, _ = logged_in("patient")
        settings = admin.get(f"{BASE_URL}/api/admin/settings", timeout=15)
        assert settings.status_code == 200
        changed = admin.patch(f"{BASE_URL}/api/admin/settings", json={"online_payment_enabled": True}, timeout=15)
        assert changed.status_code == 200 and changed.json()["online_payment_enabled"] is True
        restored = admin.patch(f"{BASE_URL}/api/admin/settings", json={"online_payment_enabled": False}, timeout=15)
        assert restored.status_code == 200 and restored.json()["online_payment_enabled"] is False
        stats = admin.get(f"{BASE_URL}/api/admin/stats", timeout=15)
        assert stats.status_code == 200 and "revenue_gnf" in stats.json()
        doctors = admin.get(f"{BASE_URL}/api/admin/doctors", timeout=15)
        assert doctors.status_code == 200 and doctors.json()["items"]
        assert patient.get(f"{BASE_URL}/api/admin/stats", timeout=15).status_code == 403
        assert patient.get(f"{BASE_URL}/api/appointments/doctor", timeout=15).status_code == 403
        assert patient.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": doctors.json()["items"][0]["id"], "amount_gnf": 1, "amount_received_gnf": 1, "patient_name": "x"}, timeout=15).status_code == 403
