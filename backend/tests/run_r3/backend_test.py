"""Backend API regression coverage for run r3: auth, RBAC, doctors, clinical records, prescriptions and billing."""
import hashlib
import hmac
import json
import os
import time
import uuid
from pathlib import Path

import pytest
import requests


BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"
RUN_ID = "r3"
ADMIN = {"email": "souleymaned441@gmail.com", "password": "Keneya2026!"}
DOCTOR = {"email": "dr.diallo@keneya.gn", "password": "Passer123!"}
SECRETARY = {"email": "secretariat@keneya.gn", "password": "Passer123!"}
PATIENT = {"email": "patient@keneya.gn", "password": "Passer123!"}


def login(credentials):
    session = requests.Session()
    response = session.post(f"{API}/auth/login", json=credentials, timeout=20)
    assert response.status_code == 200, response.text
    return session, response.json()


@pytest.fixture(scope="module")
def sessions():
    return {
        "admin": login(ADMIN),
        "doctor": login(DOCTOR),
        "secretary": login(SECRETARY),
        "patient": login(PATIENT),
    }


@pytest.fixture(scope="module")
def registered_patient():
    session = requests.Session()
    email = f"{RUN_ID}.{uuid.uuid4().hex[:10]}@example.com"
    payload = {"email": email, "password": "Register123!", "name": "TEST_r3 Patient", "phone": "+224620000099"}
    response = session.post(f"{API}/auth/register", json=payload, timeout=20)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["role"] == "patient"
    assert body["email"] == email
    return session, body


@pytest.fixture(scope="module")
def doctor_profile(sessions):
    response = sessions["doctor"][0].get(f"{API}/doctors", params={"q": "Mariama Diallo", "limit": 50}, timeout=20)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items
    profile = next((item for item in items if item.get("user_id") == sessions["doctor"][1]["id"]), items[0])
    return profile


@pytest.fixture(scope="module")
def free_slot(doctor_profile):
    response = requests.get(f"{API}/slots", params={"doctor_id": doctor_profile["id"]}, timeout=20)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items
    return items[0]


def test_root_and_public_config():
    root = requests.get(f"{API}/", timeout=20)
    config = requests.get(f"{API}/config", timeout=20)
    assert root.status_code == 200 and root.json()["status"] == "ok"
    assert config.status_code == 200 and config.json()["currency"] == "GNF"
    assert config.json()["video_teleconsultation_enabled"] is False
    assert config.json()["online_payment_enabled"] is False


def test_register_login_me_refresh_logout(registered_patient):
    session, user = registered_patient
    assert user["role"] == "patient"
    assert session.cookies.get("access_token")
    cookie = session.cookies.get_dict()["access_token"]
    assert cookie
    me = session.get(f"{API}/auth/me", timeout=20)
    assert me.status_code == 200 and me.json()["id"] == user["id"]
    refresh = session.post(f"{API}/auth/refresh", timeout=20)
    assert refresh.status_code == 200 and refresh.json()["email"] == user["email"]
    logout = session.post(f"{API}/auth/logout", timeout=20)
    assert logout.status_code == 200
    assert session.get(f"{API}/auth/me", timeout=20).status_code == 401
    relogin = session.post(f"{API}/auth/login", json={"email": user["email"], "password": "Register123!"}, timeout=20)
    assert relogin.status_code == 200


def test_login_sets_http_only_cookies_and_me_for_all_roles(sessions):
    for role, (session, user) in sessions.items():
        assert user["role"] == role
        assert session.cookies.get("access_token")
        assert session.cookies.get("refresh_token")
        me = session.get(f"{API}/auth/me", timeout=20)
        assert me.status_code == 200 and me.json()["role"] == role


def test_forgot_password_is_generic_for_existing_and_unknown():
    known = requests.post(f"{API}/auth/forgot-password", json={"email": PATIENT["email"]}, timeout=20)
    unknown = requests.post(f"{API}/auth/forgot-password", json={"email": f"unknown-{RUN_ID}@example.com"}, timeout=20)
    assert known.status_code == 200 and unknown.status_code == 200
    assert known.json() == unknown.json()


def test_invalid_reset_password_is_rejected():
    response = requests.post(f"{API}/auth/reset-password", json={"token": "not-a-real-token", "password": "NewPass123!"}, timeout=20)
    assert response.status_code == 400
    assert "invalide" in response.json()["detail"].lower()


def test_doctors_meta_filters_and_detail(doctor_profile):
    meta = requests.get(f"{API}/doctors/meta", timeout=20)
    listing = requests.get(f"{API}/doctors", params={"specialty": doctor_profile["specialty"], "district": doctor_profile["district"]}, timeout=20)
    detail = requests.get(f"{API}/doctors/{doctor_profile['id']}", timeout=20)
    assert meta.status_code == 200 and doctor_profile["specialty"] in meta.json()["specialties"]
    assert listing.status_code == 200 and listing.json()["items"]
    assert all(item["specialty"] == doctor_profile["specialty"] for item in listing.json()["items"])
    assert detail.status_code == 200 and detail.json()["id"] == doctor_profile["id"]


def test_patient_rbac_blocks_staff_endpoints(sessions):
    patient = sessions["patient"][0]
    endpoints = [
        ("get", f"{API}/appointments/doctor", {"params": {}}),
        ("get", f"{API}/admin/settings", {}),
        ("get", f"{API}/billing/journal", {"params": {"doctor_id": "none"}}),
        ("patch", f"{API}/admin/settings", {"json": {"online_payment_enabled": True}}),
    ]
    for method, url, kwargs in endpoints:
        response = getattr(patient, method)(url, timeout=20, **kwargs)
        assert response.status_code == 403, (method, url, response.status_code, response.text)


def test_in_person_booking_and_patient_mine(registered_patient, doctor_profile, free_slot):
    session, patient = registered_patient
    response = session.post(f"{API}/appointments/book", json={"slot_id": free_slot["id"], "mode": "IN_PERSON", "reason": "TEST_r3 consultation"}, timeout=20)
    assert response.status_code == 200, response.text
    appointment = response.json()
    assert appointment["mode"] == "IN_PERSON" and appointment["patient_id"] == patient["id"]
    mine = session.get(f"{API}/appointments/mine", timeout=20)
    assert mine.status_code == 200 and any(item["id"] == appointment["id"] for item in mine.json()["items"])
    return appointment


def test_video_booking_is_blocked_when_global_flag_disabled(sessions, doctor_profile):
    slots = requests.get(f"{API}/slots", params={"doctor_id": doctor_profile["id"]}, timeout=20).json()["items"]
    assert slots
    response = sessions["patient"][0].post(f"{API}/appointments/book", json={"slot_id": slots[-1]["id"], "mode": "VIDEO"}, timeout=20)
    assert response.status_code == 400
    assert "vidéo" in response.json()["detail"].lower()


def test_doctor_agenda_and_status_update(sessions, doctor_profile):
    doctor = sessions["doctor"][0]
    response = doctor.get(f"{API}/appointments/doctor", timeout=20)
    assert response.status_code == 200 and isinstance(response.json()["items"], list)
    # Verify role-protected status endpoint rejects a fabricated id without mutating data.
    missing = doctor.patch(f"{API}/appointments/not-real/status", json={"status": "COMPLETED"}, timeout=20)
    assert missing.status_code == 404


def test_dmp_write_read_and_access_control(sessions, registered_patient):
    patient_session, patient = registered_patient
    payload = {
        "patient_id": patient["id"],
        "allergies": ["TEST_r3 allergy"],
        "antecedents": "TEST_r3 sensitive history",
        "blood_type": "O+",
        "vitals": {"tension": "120/80", "pouls": "72"},
    }
    saved = sessions["doctor"][0].put(f"{API}/records", json=payload, timeout=20)
    assert saved.status_code == 200 and saved.json()["antecedents"] == payload["antecedents"]
    note = sessions["doctor"][0].post(f"{API}/records/note", json={"patient_id": patient["id"], "note": "TEST_r3 clinical note", "diagnosis": "TEST_r3 diagnosis"}, timeout=20)
    assert note.status_code == 200 and note.json()["clinical_notes"][-1]["note"] == "TEST_r3 clinical note"
    read_patient = patient_session.get(f"{API}/records/{patient['id']}", timeout=20)
    assert read_patient.status_code == 200 and read_patient.json()["encryption"] == "AES-256-GCM"
    assert read_patient.json()["allergies"] == payload["allergies"]
    unauthorized = requests.get(f"{API}/records/{patient['id']}", timeout=20)
    assert unauthorized.status_code == 401


def test_prescription_create_mine_verify_and_drugs(sessions, registered_patient):
    patient_session, patient = registered_patient
    doctor = sessions["doctor"][0]
    drugs = requests.get(f"{API}/prescriptions/drugs", timeout=20)
    assert drugs.status_code == 200 and "Paracétamol 500mg" in drugs.json()["items"]
    payload = {"patient_id": patient["id"], "patient_name": patient["name"], "items": [{"name": "Paracétamol 500mg", "dosage": "1 comprimé", "duration": "3 jours", "instructions": "Après repas"}], "notes": "TEST_r3 notes"}
    created = doctor.post(f"{API}/prescriptions", json=payload, timeout=20)
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["code"].startswith("ORD-") and body["items"][0]["name"] == payload["items"][0]["name"]
    mine = patient_session.get(f"{API}/prescriptions/mine", timeout=20)
    verify = requests.get(f"{API}/prescriptions/verify/{body['code']}", timeout=20)
    assert mine.status_code == 200 and any(item["code"] == body["code"] for item in mine.json()["items"])
    assert verify.status_code == 200 and verify.json()["valid"] is True


def test_cash_billing_change_and_journal(sessions, doctor_profile):
    secretary = sessions["secretary"][0]
    amount = 12345
    response = secretary.post(f"{API}/billing/cash", json={"doctor_id": doctor_profile["id"], "amount_gnf": amount, "amount_received_gnf": 20000, "patient_name": "TEST_r3 cash"}, timeout=20)
    assert response.status_code == 200, response.text
    invoice = response.json()
    assert invoice["status"] == "SUCCESSFUL" and invoice["change_gnf"] == 7655
    journal = secretary.get(f"{API}/billing/journal", params={"doctor_id": doctor_profile["id"]}, timeout=20)
    assert journal.status_code == 200 and journal.json()["total_cash"] >= amount


def test_cash_rejects_insufficient_amount(sessions, doctor_profile):
    response = sessions["secretary"][0].post(f"{API}/billing/cash", json={"doctor_id": doctor_profile["id"], "amount_gnf": 10000, "amount_received_gnf": 9999, "patient_name": "TEST_r3 insufficient"}, timeout=20)
    assert response.status_code == 400


def test_push_ussd_polling_and_webhook_idempotence(sessions, doctor_profile):
    secretary = sessions["secretary"][0]
    created = secretary.post(f"{API}/billing/push-ussd", json={"doctor_id": doctor_profile["id"], "amount_gnf": 22222, "method": "ORANGE_MONEY", "phone": "+224620000099", "patient_name": "TEST_r3 mobile"}, timeout=20)
    assert created.status_code == 200, created.text

    invoice = created.json()
    assert invoice["status"] == "PENDING" and invoice["ussd_code"] == "*144#"
    status = secretary.get(f"{API}/billing/invoices/{invoice['id']}", timeout=20)
    assert status.status_code == 200
    secret = os.environ["MOBILE_MONEY_WEBHOOK_SECRET"]
    payload = {"event_id": f"{RUN_ID}-{uuid.uuid4().hex}", "reference": invoice["reference"], "status": "SUCCESSFUL"}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    webhook = requests.post(f"{API}/billing/webhook", data=raw, headers={"Content-Type": "application/json", "X-Signature": signature}, timeout=20)
    duplicate = requests.post(f"{API}/billing/webhook", data=raw, headers={"Content-Type": "application/json", "X-Signature": signature}, timeout=20)
    assert webhook.status_code == 200 and webhook.json()["status"] == "processed"
    assert duplicate.status_code == 200 and duplicate.json()["status"] == "duplicate_ignored"
    final = secretary.get(f"{API}/billing/invoices/{invoice['id']}", timeout=20)
    assert final.status_code == 200 and final.json()["status"] == "SUCCESSFUL"


def test_doctor_cannot_update_another_doctors_appointment(sessions, doctor_profile):
    admin = sessions["admin"][0]
    doctor = sessions["doctor"][0]
    all_appts = admin.get(f"{API}/appointments/doctor", timeout=20)
    assert all_appts.status_code == 200
    own_ids = {item["id"] for item in doctor.get(f"{API}/appointments/doctor", timeout=20).json()["items"]}
    other = next((item for item in all_appts.json()["items"] if item["id"] not in own_ids), None)
    if other is None:
        pytest.skip("No appointment belonging to another doctor was available")
    response = doctor.patch(f"{API}/appointments/{other['id']}/status", json={"status": other["status"]}, timeout=20)
    assert response.status_code == 403



def test_webhook_rejects_bad_signature(sessions, doctor_profile):
    secretary = sessions["secretary"][0]
    created = secretary.post(f"{API}/billing/push-ussd", json={"doctor_id": doctor_profile["id"], "amount_gnf": 11111, "method": "MTN_MOMO", "phone": "+224620000099", "patient_name": "TEST_r3 bad sig"}, timeout=20)
    assert created.status_code == 200
    payload = json.dumps({"event_id": f"{RUN_ID}-bad-{uuid.uuid4().hex}", "reference": created.json()["reference"], "status": "SUCCESSFUL"}).encode()
    bad = requests.post(f"{API}/billing/webhook", data=payload, headers={"Content-Type": "application/json", "X-Signature": "bad"}, timeout=20)
    assert bad.status_code == 401


def test_admin_settings_stats_and_feature_flag_restore(sessions):
    admin = sessions["admin"][0]
    settings = admin.get(f"{API}/admin/settings", timeout=20)
    stats = admin.get(f"{API}/admin/stats", timeout=20)
    assert settings.status_code == 200 and settings.json()["video_teleconsultation_enabled"] is False
    assert stats.status_code == 200 and {"patients", "doctors", "appointments", "revenue_gnf"}.issubset(stats.json())
    updated = admin.patch(f"{API}/admin/settings", json={"video_teleconsultation_enabled": True}, timeout=20)
    assert updated.status_code == 200 and updated.json()["video_teleconsultation_enabled"] is True
    restored = admin.patch(f"{API}/admin/settings", json={"video_teleconsultation_enabled": False}, timeout=20)
    assert restored.status_code == 200 and restored.json()["video_teleconsultation_enabled"] is False


def test_cors_credentials_explicit_origin():
    origin = os.environ.get("FRONTEND_URL")
    response = requests.options(f"{API}/auth/me", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}, timeout=20)
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-credentials") == "true"
    assert response.headers.get("access-control-allow-origin") == origin
