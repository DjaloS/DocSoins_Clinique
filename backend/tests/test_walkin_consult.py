"""Tests : accueil sans rendez-vous (nouveau patient, patient existant + code, code faux, secrétaire sans dossier) et fin de consultation.
Lancer : cd /app/backend && python -m pytest tests/test_walkin_consult.py -v -p no:xdist
"""
import os
import random
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402
from security import decrypt_json  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


def phone():
    return f"+224 62{random.randint(0, 9)} {random.randint(10, 99)} {random.randint(10, 99)} {random.randint(10, 99)}"


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    did = db.doctors.find_one({"user_id": str(doc["_id"])})["id"]
    sec = db.users.find_one({"email": "secretariat@keneya.gn"})
    created = []
    had_mfa = sec.get("mfa_enabled")
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": True}})  # simule une session MFA validée
    yield {"doc": doc, "did": did, "sec": sec, "created": created}
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": had_mfa}} if had_mfa is not None else {"$unset": {"mfa_enabled": ""}})
    ids = [str(i) for i in created]
    db.users.delete_many({"_id": {"$in": created}})
    for c in ("appointments", "walkin_codes", "record_access_log", "patient_records", "consultations", "prescriptions", "rx_share_links"):
        db[c].delete_many({"patient_id": {"$in": ids}})


def _new(ctx, who, ph=None):
    body = {"first_name": "TEST", "last_name": f"Walkin{uuid.uuid4().hex[:4]}", "birth_date": "1996-05-01", "phone": ph or phone(), "doctor_id": ctx["did"]}
    return requests.post(f"{API}/walkin/new", headers=H(ctx[who]), json=body)


def test_new_patient_creates_arrived_walkin_and_care_link(ctx):
    r = _new(ctx, "sec")
    assert r.status_code == 200, r.text
    d = r.json()
    from bson import ObjectId
    ctx["created"].append(ObjectId(d["patient"]["id"]))
    a = d["appointment"]
    assert a["type"] == "WALK_IN" and a["status"] == "ARRIVED" and a["doctor_id"] == ctx["did"]
    agenda = requests.get(f"{API}/appointments/doctor", headers=H(ctx["doc"])).json()["items"]
    assert any(x["id"] == a["id"] for x in agenda)
    assert requests.get(f"{API}/records/{d['patient']['id']}", headers=H(ctx["doc"])).status_code == 200
    assert db.record_access_log.find_one({"patient_id": d["patient"]["id"], "basis": "walk_in"})
    ctx["new"] = d


def test_secretary_still_has_no_record_access(ctx):
    pid = ctx["new"]["patient"]["id"]
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["sec"])).status_code == 403
    assert requests.post(f"{API}/consultations/finish", headers=H(ctx["sec"]), json={}).status_code == 403


def test_existing_phone_needs_code_then_wrong_and_right_code(ctx):
    pid = ctx["new"]["patient"]["id"]
    ph = db.users.find_one({"_id": ctx["created"][0]})["phone"]
    db.appointments.delete_many({"patient_id": pid})
    r = _new(ctx, "sec", ph.replace(" ", ""))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "PHONE_EXISTS"
    assert db.users.count_documents({"phone": ph}) == 1
    assert requests.post(f"{API}/walkin/code", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"]}).status_code == 200
    rec = db.walkin_codes.find_one({"patient_id": pid, "used": False})
    code = decrypt_json(rec["code_enc"])["code"]
    wrong = "000000" if code != "000000" else "111111"
    bad = requests.post(f"{API}/walkin/verify", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"], "code": wrong})
    assert bad.status_code == 400 and "incorrect" in bad.json()["detail"]
    assert not db.appointments.find_one({"patient_id": pid})
    ok = requests.post(f"{API}/walkin/verify", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"], "code": code})
    assert ok.status_code == 200 and ok.json()["appointment"]["status"] == "ARRIVED"
    again = requests.post(f"{API}/walkin/verify", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"], "code": code})
    assert again.status_code == 400


def test_finish_consultation_saves_and_closes(ctx):
    pid = ctx["new"]["patient"]["id"]
    appt = db.appointments.find_one({"patient_id": pid, "status": "ARRIVED"})
    rec = {"patient_id": pid, "allergies": [], "antecedents": "", "treatments": "", "vitals": {"poids": "60", "taille": "165", "spo2": "98"}}
    body = {"client_ref": uuid.uuid4().hex, "patient_id": pid, "appointment_id": appt["id"], "record": rec,
            "motif": "Fièvre", "note": "TDR palu positif", "diagnosis": "Paludisme simple"}
    r = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)
    assert r.status_code == 200, r.text
    assert db.appointments.find_one({"id": appt["id"]})["status"] == "COMPLETED"
    data = requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).json()
    assert data["vitals"]["spo2"] == "98" and len(data["vitals_history"]) == 1
    assert data["clinical_notes"][-1]["motif"] == "Fièvre"
    assert requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body).json()["id"] == r.json()["id"]


def test_cash_refuses_other_doctor_appointment(ctx):
    other = db.appointments.find_one({"doctor_id": {"$ne": ctx["did"]}})
    if not other:
        pytest.skip("aucun RDV d'un autre médecin")
    r = requests.post(f"{API}/billing/cash", headers=H(ctx["doc"]), json={"doctor_id": ctx["did"], "amount_gnf": 1, "amount_received_gnf": 1,
                                                                          "patient_name": "TEST", "appointment_id": other["id"]})
    assert r.status_code == 403


def test_emergency_walkin_requires_emergency_access(ctx):
    pid = ctx["new"]["patient"]["id"]
    db.appointments.delete_many({"patient_id": pid})
    assert requests.post(f"{API}/walkin/emergency", headers=H(ctx["doc"]), json={"patient_id": pid}).status_code == 403
    assert requests.post(f"{API}/care/emergency", headers=H(ctx["doc"]), json={"patient_id": pid, "reason": "Patient sans téléphone"}).status_code == 200
    r = requests.post(f"{API}/walkin/emergency", headers=H(ctx["doc"]), json={"patient_id": pid})
    assert r.status_code == 200 and r.json()["appointment"]["status"] == "ARRIVED"
    db.emergency_access.delete_many({"patient_id": pid})
