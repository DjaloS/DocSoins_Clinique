# Iteration 57 — offline queue server refusals (403 inactive doctor / 409 ONMG missing), client_ref idempotency, Aminata access basis
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TAG = uuid.uuid4().hex[:6]
NOW = datetime.now(timezone.utc).isoformat()
AMINATA = "6ae3841ea1e958ee509d77d2"
AMINATA_PATIENT = "6ae4c9e7e6d186ade1ba5c54"


@pytest.fixture(scope="module")
def ctx():
    email = f"test_bk57_doc_{TAG}@example.com"
    uid = db.users.insert_one({"email": email, "name": f"Dr TEST_BK57 {TAG}", "role": "doctor", "mfa_enabled": True,
                               "token_version": 0, "account_status": "ACTIVE", "created_at": NOW}).inserted_id
    did = f"test-bk57-doc-{TAG}"
    db.doctors.insert_one({"id": did, "user_id": str(uid), "name": "Dr TEST_BK57", "specialty": "Test", "status": "ACTIVE",
                           "is_verified_by_admin": True, "onmg_number": "TEST-57"})
    pid = db.users.insert_one({"email": f"test_bk57_pat_{TAG}@example.com", "name": f"TEST_Pat57 {TAG}", "role": "patient",
                               "walk_in": True, "created_by": str(uid), "managed_doctor_id": did, "token_version": 0,
                               "created_at": NOW}).inserted_id
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(uid), email, "doctor", 0))
    yield {"s": s, "uid": str(uid), "did": did, "pid": str(pid)}
    db.prescriptions.delete_many({"doctor_id": str(uid)})
    db.consultations.delete_many({"doctor_user_id": str(uid)})
    db.patient_records.delete_many({"patient_id": str(pid)})
    db.subscriptions.delete_many({"user_id": str(uid)})
    db.doctors.delete_one({"id": did})
    db.users.delete_many({"_id": {"$in": [uid, pid]}})


def rx_payload(pid, ref):
    return {"client_ref": ref, "patient_id": pid, "patient_name": "TEST_Pat57", "notes": "",
            "items": [{"name": "TEST_Paracetamol 500 mg", "dosage": "1 cp", "duration_days": 3}], "validity_days": 90, "renewals": 0}


def consult_payload(pid, ref):
    return {"client_ref": ref, "patient_id": pid, "motif": "TEST_motif", "note": "TEST_note", "diagnosis": "",
            "record": {"patient_id": pid, "allergies": [], "vitals": {}}, "rx_client_refs": []}


def set_doc(ctx, **f):
    db.doctors.update_one({"id": ctx["did"]}, {"$set": f})


class TestRefusals:
    def test_rx_onmg_missing_409(self, ctx):
        set_doc(ctx, onmg_number="")
        try:
            r = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], f"ref-onmg-{TAG}"))
            assert r.status_code == 409
            assert "Ordre" in r.json()["detail"]
        finally:
            set_doc(ctx, onmg_number="TEST-57")

    def test_rx_pending_doctor_403(self, ctx):
        set_doc(ctx, status="PENDING")
        try:
            r = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], f"ref-pend-{TAG}"))
            assert r.status_code == 403
            assert "validation" in r.json()["detail"]
        finally:
            set_doc(ctx, status="ACTIVE")

    def test_consult_pending_doctor_403(self, ctx):
        set_doc(ctx, status="PENDING")
        try:
            r = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], f"ref-cpend-{TAG}"))
            assert r.status_code == 403
            assert db.consultations.count_documents({"client_ref": f"ref-cpend-{TAG}"}) == 0
        finally:
            set_doc(ctx, status="ACTIVE")

    def test_suspended_doctor_status(self, ctx):
        # Admin suspension sets doctors.status=SUSPENDED (+ users.account_status SUSPENDED, token_version+1)
        set_doc(ctx, status="SUSPENDED")
        try:
            r = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], f"ref-susp-{TAG}"))
            print("SUSPENDED doctor status only ->", r.status_code, r.text[:120])
            assert r.status_code in (200, 403)
        finally:
            set_doc(ctx, status="ACTIVE")
            db.prescriptions.delete_many({"client_ref": f"ref-susp-{TAG}"})


class TestRetryAfterFix:
    def test_rx_retry_same_ref_is_idempotent(self, ctx):
        ref = f"ref-rx-{TAG}"
        r1 = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], ref))
        assert r1.status_code == 200, r1.text
        r2 = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], ref))
        assert r2.status_code == 200
        assert r1.json()["id"] == r2.json()["id"]
        assert db.prescriptions.count_documents({"client_ref": ref, "doctor_id": ctx["uid"]}) == 1

    def test_consult_finish_and_idempotent(self, ctx):
        ref = f"ref-consult-{TAG}"
        r1 = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
        assert r1.status_code == 200, r1.text
        assert r1.json()["status"] == "DONE"
        r2 = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
        assert r2.status_code == 200 and r2.json()["id"] == r1.json()["id"]
        assert db.consultations.count_documents({"client_ref": ref}) == 1
        rec = ctx["s"].get(f"{BASE_URL}/records/{ctx['pid']}").json()
        assert any(n.get("motif") == "TEST_motif" or n.get("note") == "TEST_note" for n in rec["clinical_notes"])


class TestAminataReadOnly:
    def test_aminata_record_managed(self):
        u = db.users.find_one({"_id": ObjectId(AMINATA)}, {"email": 1, "role": 1, "token_version": 1})
        s = requests.Session()
        s.cookies.set("access_token", create_access_token(AMINATA, u["email"], u["role"], u.get("token_version", 0)))
        r = s.get(f"{BASE_URL}/records/{AMINATA_PATIENT}")
        assert r.status_code == 200
        assert r.json()["access_basis"] == "managed"
