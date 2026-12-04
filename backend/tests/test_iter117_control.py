"""Iteration 117 : contrôle (délai + créneau / sans créneau), avis de contrôle patient, compte rendu (prochain RDV).
S'appuie sur les 2 consultations créées par le run UI de l'itération 117 (ids passés en variables d'env ou par défaut ci-dessous).
Lancer : cd /app/backend && python -m pytest tests/test_iter117_control.py -v
"""
import os

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
C_SLOT = os.environ.get("I117_C_SLOT", "2f2cd2e9-d1eb-49ca-b60b-323f38c7e175")      # Aissatou, contrôle 7 jours + créneau
C_NOSLOT = os.environ.get("I117_C_NOSLOT", "d7379f53-cf54-4483-bbee-7363edb829b0")  # Mamadou, contrôle 2 semaines sans créneau
R_SLOT, R_NOSLOT = "25772c9d-fedd-4564-98c9-6edb8634ea35", "d6e45b48-1e35-493d-b958-44405c328cd8"


def H(email):
    u = db.users.find_one({"email": email})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def cons():
    a, b = db.consultations.find_one({"id": C_SLOT}), db.consultations.find_one({"id": C_NOSLOT})
    if not a or not b:
        pytest.skip("Consultations de l'itération 117 absentes")
    return a, b


# Contrôle enregistré dans la consultation (champ control + followup)
def test_control_with_slot_persisted(cons):
    c = cons[0]["control"]
    assert c["days"] == 7 and c["label"] == "7 jours" and c["appointment_id"]
    ap = db.appointments.find_one({"id": c["appointment_id"]})
    assert ap and ap["date"] == c["date"] and ap["start_time"] == c["start_time"] and ap["status"] == "CONFIRMED"
    assert cons[0]["followup"].startswith("mardi 24 novembre 2026")


def test_control_without_slot_persisted(cons):
    c = cons[1]["control"]
    assert c["days"] == 14 and c["appointment_id"] is None and c["date"] is None
    assert cons[1]["followup"] == "Contrôle conseillé dans 2 semaines, sans rendez-vous"
    n = db.appointments.count_documents({"patient_id": cons[1]["patient_id"], "created_at": {"$gt": cons[1]["finished_at"]}})
    assert n == 0, "aucun RDV ne doit être créé sans créneau"


# Lecture de la consultation (doctor) : control renvoyé
def test_consultation_detail_returns_control(cons):
    r = requests.get(f"{API}/consultations/{C_NOSLOT}", headers=H("dr.diallo@keneya.gn"), timeout=20)
    if r.status_code == 404:
        pytest.skip("pas de route GET /consultations/{id}")
    assert r.status_code == 200, r.text
    d = r.json()
    body = d.get("current") or d
    assert (body.get("control") or {}).get("days") == 14
    assert "sans rendez-vous" in body.get("followup", "")


# Avis de contrôle côté patient
def test_control_advice_patient_without_slot():
    r = requests.get(f"{API}/consultations/mine/control-advice", headers=H("demo.patient2@keneya.gn"), timeout=20)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1 and items[0]["label"] == "2 semaines"
    assert items[0]["doctor_id"] == "9e520d19-cf4f-421d-95f5-cf8fcb12bbe4"
    assert items[0]["doctor_name"]


def test_control_advice_patient_with_booked_slot_is_empty():
    r = requests.get(f"{API}/consultations/mine/control-advice", headers=H("demo.patient1@keneya.gn"), timeout=20)
    assert r.status_code == 200
    assert all(i["label"] != "7 jours" for i in r.json()["items"])


def test_control_advice_forbidden_for_doctor_and_anonymous():
    assert requests.get(f"{API}/consultations/mine/control-advice", headers=H("dr.diallo@keneya.gn"), timeout=20).status_code == 403
    assert requests.get(f"{API}/consultations/mine/control-advice", timeout=20).status_code in (401, 403)


# Compte rendu : rubrique « Prochain rendez-vous » = date longue / texte sans RDV
@pytest.mark.parametrize("rid,expected", [(R_SLOT, "mardi 24 novembre 2026 à 10 h 00"), (R_NOSLOT, "Contrôle conseillé dans 2 semaines, sans rendez-vous")])
def test_report_document_next_appointment(rid, expected):
    r = requests.get(f"{API}/reports/{rid}/document", headers=H("dr.diallo@keneya.gn"), timeout=20)
    assert r.status_code == 200, r.text
    assert expected in str(r.json())
    assert "Aucun contrôle prévu" not in str(r.json())


# Pré-remplissage : constantes reprises dans le brouillon
def test_report_prefill_vitals_in_draft():
    rep = db.medical_reports.find_one({"id": R_SLOT}, {"_id": 0})
    r = requests.get(f"{API}/reports/{R_SLOT}/document", headers=H("dr.diallo@keneya.gn"), timeout=20)
    txt = str(r.json())
    assert "Tension 14/9" in txt and "37,1" in txt
    assert rep is not None
