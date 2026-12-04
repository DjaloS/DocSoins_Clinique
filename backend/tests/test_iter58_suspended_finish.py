# Iteration 58 — SUSPENDED doctor blocked (403 'Compte suspendu…'), consultations/finish PROCESSING stub: 503 while processing, rollback on crash, DONE on duplicate
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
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


@pytest.fixture(scope="module")
def ctx():
    email = f"test_bk58_doc_{TAG}@example.com"
    uid = db.users.insert_one({"email": email, "name": f"Dr TEST_BK58 {TAG}", "role": "doctor", "mfa_enabled": True,
                               "token_version": 0, "account_status": "ACTIVE", "created_at": NOW}).inserted_id
    did = f"test-bk58-doc-{TAG}"
    db.doctors.insert_one({"id": did, "user_id": str(uid), "name": "Dr TEST_BK58", "specialty": "Test", "status": "ACTIVE",
                           "is_verified_by_admin": True, "onmg_number": "TEST-58"})
    pid = db.users.insert_one({"email": f"test_bk58_pat_{TAG}@example.com", "name": f"TEST_Pat58 {TAG}", "role": "patient",
                               "walk_in": True, "created_by": str(uid), "managed_doctor_id": did, "token_version": 0,
                               "created_at": NOW}).inserted_id
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(uid), email, "doctor", 0))
    yield {"s": s, "uid": str(uid), "did": did, "pid": str(pid)}
    db.prescriptions.delete_many({"doctor_id": str(uid)})
    db.consultations.delete_many({"doctor_user_id": str(uid)})
    db.patient_records.delete_many({"patient_id": str(pid)})
    db.subscriptions.delete_many({"user_id": str(uid)})
    for c in ("notifications", "record_access_log", "record_access_logs", "access_logs", "admin_audit_logs"):
        db[c].delete_many({"$or": [{"user_id": {"$in": [str(uid), str(pid)]}}, {"actor_id": str(uid)}, {"patient_id": str(pid)}]})
    db.doctors.delete_one({"id": did})
    db.users.delete_many({"_id": {"$in": [uid, pid]}})


def rx_payload(pid, ref):
    return {"client_ref": ref, "patient_id": pid, "patient_name": "TEST_Pat58", "notes": "",
            "items": [{"name": "TEST_Paracetamol 500 mg", "dosage": "1 cp", "duration_days": 3}], "validity_days": 90, "renewals": 0}


def consult_payload(pid, ref):
    return {"client_ref": ref, "patient_id": pid, "motif": "TEST_motif58", "note": "TEST_note58", "diagnosis": "",
            "record": {"patient_id": pid, "allergies": [], "vitals": {}}, "rx_client_refs": []}


class TestSuspended:
    def test_rx_suspended_403(self, ctx):
        db.doctors.update_one({"id": ctx["did"]}, {"$set": {"status": "SUSPENDED"}})
        try:
            ref = f"ref-susp-rx-{TAG}"
            r = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], ref))
            assert r.status_code == 403, r.text
            assert r.json()["detail"] == "Compte suspendu par l'administrateur"
            assert db.prescriptions.count_documents({"client_ref": ref}) == 0
            r2 = ctx["s"].post(f"{BASE_URL}/prescriptions", json=rx_payload(ctx["pid"], ref + "b"))
            assert r2.status_code == 403, r2.text
            assert r2.json()["detail"] == "Compte suspendu par l'administrateur"
        finally:
            db.doctors.update_one({"id": ctx["did"]}, {"$set": {"status": "ACTIVE"}})

    def test_finish_suspended_403(self, ctx):
        db.doctors.update_one({"id": ctx["did"]}, {"$set": {"status": "SUSPENDED"}})
        try:
            ref = f"ref-susp-c-{TAG}"
            r = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
            assert r.status_code == 403, r.text
            assert r.json()["detail"] == "Compte suspendu par l'administrateur"
            assert db.consultations.count_documents({"client_ref": ref}) == 0
        finally:
            db.doctors.update_one({"id": ctx["did"]}, {"$set": {"status": "ACTIVE"}})

    def test_pending_message_unchanged(self, ctx):
        db.doctors.update_one({"id": ctx["did"]}, {"$set": {"status": "PENDING"}})
        try:
            r = ctx["s"].post(f"{BASE_URL}/v1/prescriptions", json=rx_payload(ctx["pid"], f"ref-pend58-{TAG}"))
            assert r.status_code == 403
            assert r.json()["detail"] == "Compte en attente de validation par l'administrateur"
        finally:
            db.doctors.update_one({"id": ctx["did"]}, {"$set": {"status": "ACTIVE"}})


class TestFinishStub:
    def test_processing_duplicate_503(self, ctx):
        ref = f"ref-proc-{TAG}"
        db.consultations.insert_one({"client_ref": ref, "doctor_user_id": ctx["uid"], "status": "PROCESSING"})
        r = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
        assert r.status_code == 503, r.text
        assert "nouvel essai" in r.json()["detail"]
        assert db.consultations.find_one({"client_ref": ref})["status"] == "PROCESSING"

    def test_done_duplicate_returns_done(self, ctx):
        ref = f"ref-done-{TAG}"
        r1 = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
        assert r1.status_code == 200, r1.text
        assert r1.json()["status"] == "DONE"
        r2 = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
        assert r2.status_code == 200
        assert r2.json()["status"] == "DONE" and r2.json()["id"] == r1.json()["id"]
        assert db.consultations.count_documents({"client_ref": ref}) == 1

    def test_crash_deletes_stub_and_retry_redoes_work(self, ctx):
        # In-process: patch _finish_work to crash after the stub is inserted, then retry with the real work
        import routers.consultations as rc
        from bson import ObjectId
        ref = f"ref-crash-{TAG}"
        body = rc.FinishIn(**consult_payload(ctx["pid"], ref))
        user = db.users.find_one({"_id": ObjectId(ctx["uid"])})
        real = rc._finish_work
        seen = {}

        async def boom(*a, **k):
            seen["stub"] = await rc.db.consultations.find_one({"client_ref": ref}, {"_id": 0})
            raise RuntimeError("TEST crash")

        async def run():
            rc._finish_work = boom
            try:
                with pytest.raises(RuntimeError):
                    await rc.finish(body, user)
            finally:
                rc._finish_work = real
            after_crash = await rc.db.consultations.count_documents({"client_ref": ref})
            res = await rc.finish(body, user)
            return after_crash, res

        after_crash, res = asyncio.run(run())
        assert seen["stub"]["status"] == "PROCESSING"
        assert after_crash == 0
        assert res["status"] == "DONE"
        doc = db.consultations.find_one({"client_ref": ref, "doctor_user_id": ctx["uid"]})
        assert doc["status"] == "DONE"
        # retry via HTTP now returns the DONE doc
        r = ctx["s"].post(f"{BASE_URL}/consultations/finish", json=consult_payload(ctx["pid"], ref))
        assert r.status_code == 200 and r.json()["id"] == res["id"]
