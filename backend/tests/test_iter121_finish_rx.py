# Iteration 121: end-of-consultation fixes - unsigned Rx "Signer et terminer", draft not recreated after finish, single invoice.
import os
import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PWD = os.environ.get("SEED_USER_PASSWORD")
MAMADOU = "6afc652e5dcba12b580d19f6"
IBRAHIMA = "6afc652e5dcba12b580d19fb"
APPT_M = "DEMO_L2_9bd6630975904d8eb50ef84e797bac57"
APPT_I = "DEMO_L2_a1d5152c12394075a78fd1f0ef101835"
REF_M = os.environ.get("ITER121_REF_M", "399e4792-9c6a-4885-8f5e-d9e759036f70")
REF_I = os.environ.get("ITER121_REF_I", "")


@pytest.fixture(scope="module")
def doc():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": "dr.diallo@keneya.gn", "password": PWD, "turnstile_token": ""})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    return s


def _consult(doc, pid, ref):
    items = doc.get(f"{BASE_URL}/api/consultations/patient/{pid}").json()["items"]
    c = [x for x in items if x["client_ref"] == ref]
    assert c, [x["client_ref"] for x in items]
    return doc.get(f"{BASE_URL}/api/consultations/{c[0]['id']}").json()


# Signer et terminer: consultation DONE, prescription linked.
def test_signed_and_finished_has_rx(doc):
    c = _consult(doc, MAMADOU, REF_M)
    rx = c["current"].get("prescriptions") or []
    assert len(rx) == 1 and rx[0]["items"], rx
    assert c["current"]["payment"]["total_gnf"] == 30000


# No draft left for the patient after finish.
def test_no_draft_after_finish(doc):
    items = doc.get(f"{BASE_URL}/api/consult-drafts").json()["items"]
    assert not [d for d in items if d["patient_id"] in (MAMADOU, IBRAHIMA)], items
    assert doc.get(f"{BASE_URL}/api/consult-drafts/{MAMADOU}").status_code == 404


# Late autosave with the finished consultRef is ignored and does not recreate a draft.
def test_put_draft_on_finished_ignored(doc):
    r = doc.put(f"{BASE_URL}/api/consult-drafts/{MAMADOU}", json={"patient_name": "Mamadou Camara", "step": "8", "data": {"consultRef": REF_M, "form": {"motif": "x"}}})
    assert r.status_code == 200 and r.json().get("ignored") == "finished", r.text
    assert doc.get(f"{BASE_URL}/api/consult-drafts/{MAMADOU}").status_code == 404


# Single invoice for the appointment (no duplicate payment).
def test_single_invoice(doc):
    c = _consult(doc, MAMADOU, REF_M)
    lines = c["current"]["payment"]["lines"]
    assert len(lines) == 1, lines


# Terminer sans l'ordonnance: consultation DONE without prescription.
def test_finish_without_rx(doc):
    if not REF_I:
        pytest.skip("ITER121_REF_I not set")
    c = _consult(doc, IBRAHIMA, REF_I)
    assert not (c["current"].get("prescriptions") or [])
    rx = doc.get(f"{BASE_URL}/api/prescriptions/patient/{IBRAHIMA}").json()["items"]
    assert not rx, rx
