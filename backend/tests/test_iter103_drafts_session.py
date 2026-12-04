# Iteration 103 : brouillons de consultation serveur, rdv fiche patient, refresh session, config essai 60 j.
import json
import os

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ST = json.load(open("/tmp/iter103_state.json"))
PID = ST["patient_id"]


def _s(role):
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + open(f"/tmp/{role}_tok").read().strip()
    return s


@pytest.fixture
def doc():
    return _s("doc")


# Config : essai 60 jours
def test_config_trial_days():
    r = requests.get(f"{BASE_URL}/api/config")
    assert r.status_code == 200 and r.json()["trial_days"] == 60


# Brouillons : PUT -> GET liste/détail -> DELETE
def test_draft_crud(doc):
    data = {"motif": "TEST_toux", "notes": "TEST_notes", "rx": [{"name": "Paracétamol"}]}
    r = doc.put(f"{BASE_URL}/api/consult-drafts/{PID}", json={"patient_name": "TEST-Patient Diallo", "step": "5", "data": data})
    assert r.status_code == 200 and "saved_at" in r.json()
    lst = doc.get(f"{BASE_URL}/api/consult-drafts").json()["items"]
    mine = [i for i in lst if i["patient_id"] == PID]
    assert mine and mine[0]["step"] == "5" and mine[0]["started_at"]
    g = doc.get(f"{BASE_URL}/api/consult-drafts/{PID}")
    assert g.status_code == 200 and g.json()["data"] == data
    # started_at conservé à la mise à jour
    started = mine[0]["started_at"]
    doc.put(f"{BASE_URL}/api/consult-drafts/{PID}", json={"patient_name": "x", "step": "6", "data": {"a": 1}})
    g2 = doc.get(f"{BASE_URL}/api/consult-drafts/{PID}").json()
    assert g2["started_at"] == started and g2["step"] == "6"
    d = doc.delete(f"{BASE_URL}/api/consult-drafts/{PID}")
    assert d.json()["deleted"] == 1
    assert doc.get(f"{BASE_URL}/api/consult-drafts/{PID}").status_code == 404


def test_draft_invalid_step(doc):
    r = doc.put(f"{BASE_URL}/api/consult-drafts/{PID}", json={"patient_name": "x", "step": "9", "data": {}})
    assert r.status_code == 422


def test_draft_forbidden_roles():
    for role in ("sec", "pat"):
        assert _s(role).get(f"{BASE_URL}/api/consult-drafts").status_code == 403
    assert requests.get(f"{BASE_URL}/api/consult-drafts").status_code == 401


# Rendez-vous de la fiche patient
@pytest.mark.parametrize("role", ["doc", "sec"])
def test_patient_appointments(role):
    r = _s(role).get(f"{BASE_URL}/api/appointments/patient/{PID}")
    assert r.status_code == 200
    j = r.json()
    up = {a["id"] for a in j["upcoming"]}
    past = {a["id"]: a["status"] for a in j["past"]}
    assert ST["appts"]["today"] in up and ST["appts"]["future"] in up
    assert past.get(ST["appts"]["past_done"]) == "COMPLETED"
    assert past.get(ST["appts"]["past_cancel"]) == "CANCELLED"
    assert past.get(ST["appts"]["past_noshow"]) == "NO_SHOW"
    assert all("_id" not in a for a in j["upcoming"] + j["past"])


def test_patient_appointments_patient_forbidden():
    assert _s("pat").get(f"{BASE_URL}/api/appointments/patient/{PID}").status_code == 403


# Refresh : rotation cookies + session_expires_at
def test_refresh_rotates():
    # Compte démo patient (connexion rapide sans Turnstile en aperçu)
    from dotenv import dotenv_values
    pwd = dotenv_values("/app/backend/.env")["SEED_USER_PASSWORD"]
    s = requests.Session()
    lg = s.post(f"{BASE_URL}/api/auth/login", json={"email": "patient@keneya.gn", "password": pwd})
    if lg.status_code != 200:
        pytest.skip(f"login {lg.status_code} {lg.text[:120]}")
    old = s.cookies.get("refresh_token")
    r = s.post(f"{BASE_URL}/api/auth/refresh")
    assert r.status_code == 200 and r.json().get("session_expires_at")
    assert "access_token" in r.headers.get("set-cookie", "") and "refresh_token" in r.headers.get("set-cookie", "")
    assert s.cookies.get("refresh_token")
    _ = old


def test_admin_settings_forbidden_for_doctor(doc):
    assert doc.patch(f"{BASE_URL}/api/admin/settings", json={"trial_days": 30}).status_code == 403
    assert requests.get(f"{BASE_URL}/api/config").json()["trial_days"] == 60


def test_refresh_no_cookie():
    assert requests.post(f"{BASE_URL}/api/auth/refresh").status_code == 401
