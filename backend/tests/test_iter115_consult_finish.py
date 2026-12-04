"""Iteration 115 : fin de consultation (409 double finish, consultation sans RDV -> RDV COMPLETED UNPAID, paiement partiel), démo allergies.
Lancer : cd /app/backend && python -m pytest tests/test_iter115_consult_finish.py -v -p no:xdist
"""
import os
import random
import uuid

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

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
    had_mfa = sec.get("mfa_enabled")
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": True}})
    c = {"doc": doc, "did": did, "sec": sec, "created": [], "invoices": []}
    yield c
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": had_mfa}} if had_mfa is not None else {"$unset": {"mfa_enabled": ""}})
    ids = [str(i) for i in c["created"]]
    for inv in db.invoices.find({"id": {"$in": c["invoices"]}}):
        field = {"CASH": "total_cash"}.get(inv["method"])
        if field:
            db.daily_cash_journals.update_one({"doctor_id": did, "date": inv["date"]}, {"$inc": {field: -inv["amount_gnf"], "count": -1}})
    db.invoices.delete_many({"id": {"$in": c["invoices"]}})
    db.receipts.delete_many({"invoice_id": {"$in": c["invoices"]}})
    db.users.delete_many({"_id": {"$in": c["created"]}})
    for coll in ("appointments", "walkin_codes", "record_access_log", "patient_records", "consultations", "prescriptions", "consult_drafts", "record_history", "notifications"):
        db[coll].delete_many({"patient_id": {"$in": ids}})
    db.notifications.delete_many({"user_id": {"$in": ids}})


def _walkin(ctx):
    body = {"first_name": "TEST", "last_name": f"Fin{uuid.uuid4().hex[:4]}", "birth_date": "1990-05-01", "phone": phone(), "doctor_id": ctx["did"]}
    r = requests.post(f"{API}/walkin/new", headers=H(ctx["sec"]), json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    ctx["created"].append(ObjectId(d["patient"]["id"]))
    return d["patient"]["id"], d["appointment"]


def _finish(ctx, pid, appt_id, ref=None):
    body = {"client_ref": ref or str(uuid.uuid4()), "patient_id": pid, "appointment_id": appt_id,
            "record": {"patient_id": pid, "allergies": [], "vitals": {"temperature": "37,5"}}, "motif": "TEST_fièvre", "diagnosis": "TEST_paludisme"}
    return requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)


# Double fin de consultation : 409 avec un autre client_ref ; idempotent avec le même
def test_finish_twice_409(ctx):
    pid, appt = _walkin(ctx)
    ref = str(uuid.uuid4())
    r1 = _finish(ctx, pid, appt["id"], ref)
    assert r1.status_code == 200, r1.text
    d = r1.json()
    assert d["status"] == "DONE" and d["appointment_id"] == appt["id"]
    assert db.appointments.find_one({"id": appt["id"]})["status"] == "COMPLETED"
    r_same = _finish(ctx, pid, appt["id"], ref)
    assert r_same.status_code == 200 and r_same.json()["id"] == d["id"]
    r2 = _finish(ctx, pid, appt["id"])
    assert r2.status_code == 409, r2.text
    assert "déjà terminée" in r2.json()["detail"]
    assert db.consultations.count_documents({"appointment_id": appt["id"], "status": "DONE"}) == 1
    # by-appointment returns the finished consultation (used to open read-only from agenda)
    r3 = requests.get(f"{API}/consultations/by-appointment/{appt['id']}", headers=H(ctx["doc"]))
    assert r3.status_code == 200 and r3.json()["id"] == d["id"]
    g = requests.get(f"{API}/consultations/{d['id']}", headers=H(ctx["doc"]))
    assert g.status_code == 200
    assert "started_at" in g.json()
    ctx["pid1"] = pid


# Consultation sans RDV ouvert : crée un RDV COMPLETED UNPAID (source consultation_sans_rdv), puis paiement partiel -> PARTIAL
def test_finish_without_appt_creates_unpaid_completed(ctx):
    pid = ctx.get("pid1") or _walkin(ctx)[0]
    r = _finish(ctx, pid, None)
    assert r.status_code == 200, r.text
    aid = r.json()["appointment_id"]
    assert aid
    a = db.appointments.find_one({"id": aid}, {"_id": 0})
    assert a["status"] == "COMPLETED" and a["payment_status"] == "UNPAID" and a["source"] == "consultation_sans_rdv"
    assert a["fee_gnf"] == 30000 and a["doctor_id"] == ctx["did"]
    agenda = requests.get(f"{API}/appointments/doctor", headers=H(ctx["doc"])).json()["items"]
    row = next((x for x in agenda if x["id"] == aid), None)
    assert row and row["status"] == "COMPLETED" and row["payment_status"] == "UNPAID"
    # Second finish without appointment_id (another client_ref) -> 409? (appointment_id None so no guard) : document behaviour
    pay = requests.post(f"{API}/billing/cash", headers=H(ctx["doc"]), json={"doctor_id": ctx["did"], "amount_gnf": 30000, "amount_received_gnf": 10000,
                        "method": "CASH", "partial": True, "patient_name": "TEST", "patient_id": pid, "appointment_id": aid, "client_ref": str(uuid.uuid4())})
    assert pay.status_code == 200, pay.text
    ctx["invoices"].append(pay.json()["id"])
    assert pay.json()["amount_gnf"] == 10000 and pay.json()["due_gnf"] == 30000
    a = db.appointments.find_one({"id": aid})
    assert a["payment_status"] == "PARTIAL" and a["paid_gnf"] == 10000


# Démo : tous les patients démo ont des allergies renseignées (ou « aucune allergie connue »)
def test_demo_patients_allergies():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    did = db.doctors.find_one({"user_id": str(doc["_id"])})["id"]
    pids = {a["patient_id"] for a in db.appointments.find({"doctor_id": did, "is_demo_data": True}, {"patient_id": 1})}
    assert pids
    missing = []
    for pid in pids:
        r = requests.get(f"{API}/records/{pid}", headers=H(doc))
        if r.status_code != 200:
            continue
        d = r.json()
        if not (d.get("allergies") or d.get("no_known_allergy")):
            missing.append((pid, {k: d.get(k) for k in ("allergies", "no_known_allergy")}))
    assert not missing, missing
