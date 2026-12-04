# Iteration 104 : brouillon 413, finish supprime le brouillon seulement après succès, rdv patient NO_SHOW.
import json
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ST = json.load(open("/tmp/iter104_state.json"))
PID = ST["test_patient_id"]


def _s(role):
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + open(f"/tmp/{role}_tok").read().strip()
    return s


@pytest.fixture
def doc():
    return _s("doc")


def _put(doc, text="TEST_iter104"):
    r = doc.put(f"{BASE_URL}/api/consult-drafts/{PID}", json={"patient_name": "TEST-Patient Diallo", "step": "3", "data": {"notes": text}})
    assert r.status_code == 200
    return r


# Taille max brouillon
def test_draft_too_big_413(doc):
    r = doc.put(f"{BASE_URL}/api/consult-drafts/{PID}", json={"patient_name": "x", "step": "2", "data": {"notes": "a" * 310_000}})
    assert r.status_code == 413
    assert "volumineux" in r.json().get("detail", "")


def test_draft_under_limit_ok(doc):
    r = doc.put(f"{BASE_URL}/api/consult-drafts/{PID}", json={"patient_name": "x", "step": "2", "data": {"notes": "a" * 250_000}})
    assert r.status_code == 200
    g = doc.get(f"{BASE_URL}/api/consult-drafts/{PID}")
    assert len(g.json()["data"]["notes"]) == 250_000
    doc.delete(f"{BASE_URL}/api/consult-drafts/{PID}")


# finish en échec : brouillon conservé
def test_finish_mismatch_keeps_draft(doc):
    _put(doc)
    r = doc.post(f"{BASE_URL}/api/consultations/finish", json={"client_ref": f"TEST_iter104_{uuid.uuid4().hex[:8]}", "patient_id": PID,
                                                               "record": {"patient_id": "other"}})
    assert r.status_code == 400
    assert doc.get(f"{BASE_URL}/api/consult-drafts/{PID}").status_code == 200


def test_finish_bad_appt_ref_type_keeps_draft(doc):
    _put(doc)
    r = doc.post(f"{BASE_URL}/api/consultations/finish", json={"client_ref": "short", "patient_id": PID, "record": {"patient_id": PID}})
    assert r.status_code == 422
    assert doc.get(f"{BASE_URL}/api/consult-drafts/{PID}").status_code == 200


# finish réussi : brouillon supprimé
def test_finish_success_deletes_draft(doc):
    _put(doc, "TEST_iter104 before finish")
    ref = f"TEST_iter104_{uuid.uuid4().hex[:8]}"
    r = doc.post(f"{BASE_URL}/api/consultations/finish", json={"client_ref": ref, "patient_id": PID, "appointment_id": ST["appts"]["test_today"],
                                                               "record": {"patient_id": PID}, "motif": "TEST_motif", "note": "TEST_note"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "DONE" and j["appointment_id"] == ST["appts"]["test_today"]
    assert doc.get(f"{BASE_URL}/api/consult-drafts/{PID}").status_code == 404
    # idempotent replay
    r2 = doc.post(f"{BASE_URL}/api/consultations/finish", json={"client_ref": ref, "patient_id": PID, "record": {"patient_id": PID}})
    assert r2.status_code == 200 and r2.json()["id"] == j["id"]


# Patient : NO_SHOW passé dans /appointments/mine
def test_patient_mine_noshow():
    r = _s("pat").get(f"{BASE_URL}/api/appointments/mine")
    assert r.status_code == 200
    j = r.json()
    items = j if isinstance(j, list) else (j.get("items") or (j.get("upcoming", []) + j.get("past", [])))
    a = [x for x in items if x["id"] == ST["appts"]["test_noshow"]]
    assert a and a[0]["status"] == "NO_SHOW"
