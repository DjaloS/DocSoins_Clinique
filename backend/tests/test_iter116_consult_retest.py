"""Iteration 116 : retest des corrections de la consultation (rx_items du compte rendu, client_ref ordonnances, followup, allergies démo, 409).
Lancer : cd /app/backend && python -m pytest tests/test_iter116_consult_retest.py -v -p no:xdist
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
SIG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


def phone():
    return f"+224 62{random.randint(0, 9)} {random.randint(10, 99)} {random.randint(10, 99)} {random.randint(10, 99)}"


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    prof = db.doctors.find_one({"user_id": str(doc["_id"])})
    had_sig = prof.get("signature_png")
    if not had_sig:
        db.doctors.update_one({"_id": prof["_id"]}, {"$set": {"signature_png": SIG}})
    sec = db.users.find_one({"email": "secretariat@keneya.gn"})
    had_mfa = sec.get("mfa_enabled")
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": True}})
    c = {"doc": doc, "did": prof["id"], "sec": sec, "created": [], "rx": [], "reports": []}
    yield c
    if not had_sig:
        db.doctors.update_one({"_id": prof["_id"]}, {"$unset": {"signature_png": ""}})
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": had_mfa}} if had_mfa is not None else {"$unset": {"mfa_enabled": ""}})
    ids = [str(i) for i in c["created"]]
    db.medical_reports.delete_many({"id": {"$in": c["reports"]}})
    for coll in ("prescription_events", "rx_share_links"):
        db[coll].delete_many({"prescription_id": {"$in": c["rx"]}})
    db.users.delete_many({"_id": {"$in": c["created"]}})
    for coll in ("appointments", "walkin_codes", "record_access_log", "patient_records", "consultations", "prescriptions", "consult_drafts",
                 "record_history", "notifications", "medical_reports"):
        db[coll].delete_many({"patient_id": {"$in": ids}})
    db.notifications.delete_many({"user_id": {"$in": ids}})


def _walkin(ctx):
    body = {"first_name": "TEST", "last_name": f"Rt{uuid.uuid4().hex[:4]}", "birth_date": "1990-05-01", "phone": phone(), "doctor_id": ctx["did"]}
    r = requests.post(f"{API}/walkin/new", headers=H(ctx["sec"]), json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    ctx["created"].append(ObjectId(d["patient"]["id"]))
    return d["patient"]["id"], d["appointment"]


def _rx(ctx, pid, name, strength, ref):
    body = {"patient_id": pid, "patient_name": "TEST Patient", "client_ref": ref,
            "items": [{"name": name, "strength": strength, "unit": "comprimé", "intakes": {"morning": 1, "evening": 1}, "duration_days": 5}]}
    r = requests.post(f"{API}/prescriptions", headers=H(ctx["doc"]), json=body)
    assert r.status_code == 200, r.text
    ctx["rx"].append(r.json()["id"])
    return r.json()


def _report(ctx, pid, refs, consult_ref=None):
    body = {"patient_id": pid, "kind": "compte_rendu", "use_ai": False, "motif": "TEST_fièvre", "diagnosis": "TEST_palu",
            "rx_client_refs": refs, "consult_ref": consult_ref, "next_appointment": "2026-11-26 à 9:30"}
    r = requests.post(f"{API}/reports/draft", headers=H(ctx["doc"]), json=body)
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    ctx["reports"].append(rid)
    v = requests.post(f"{API}/reports/{rid}/validate", headers=H(ctx["doc"]))
    assert v.status_code == 200, v.text
    return rid


# Ordonnances du patient : client_ref présent (Imprimer de l'écran de fin filtre dessus)
def test_prescriptions_patient_has_client_ref(ctx):
    pid, appt = _walkin(ctx)
    ctx["pid"], ctx["appt"] = pid, appt
    ref = str(uuid.uuid4())
    _rx(ctx, pid, "TEST_Claradol 500 mg", "500 mg", ref)
    ctx["ref_a"] = ref
    r = requests.get(f"{API}/prescriptions/patient/{pid}", headers=H(ctx["doc"]))
    assert r.status_code == 200
    items = r.json()["items"]
    assert any(x.get("client_ref") == ref for x in items), [x.get("client_ref") for x in items]


# Compte rendu : rx_items = ordonnance référencée (rx_client_refs), pas la dernière ordonnance du jour
def test_report_document_uses_rx_client_refs(ctx):
    pid = ctx["pid"]
    ref_b = str(uuid.uuid4())
    _rx(ctx, pid, "TEST_Artemether", "20 mg", ref_b)  # plus récente, ne doit PAS apparaître
    rid = _report(ctx, pid, [ctx["ref_a"]])
    d = requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["doc"])).json()
    names = [i["name"] for i in d["rx_items"]]
    assert names == ["TEST_Claradol 500 mg"], names
    ctx["ref_b"] = ref_b


# Compte rendu sans rx_client_refs mais avec consult_ref : rx_items via la consultation terminée (rx_client_refs), followup conservé
def test_report_via_consult_ref_and_followup(ctx):
    pid, appt = ctx["pid"], ctx["appt"]
    cref = str(uuid.uuid4())
    rid = _report(ctx, pid, [], consult_ref=cref)
    body = {"client_ref": cref, "patient_id": pid, "appointment_id": appt["id"], "rx_client_refs": [ctx["ref_a"]],
            "followup": "2026-11-26T09:30", "record": {"patient_id": pid, "allergies": [], "no_known_allergy": True, "vitals": {"temperature": "37,5"}},
            "motif": "TEST_fièvre", "diagnosis": "TEST_palu"}
    f = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)
    assert f.status_code == 200, f.text
    cid = f.json()["id"]
    d = requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["doc"])).json()
    assert [i["name"] for i in d["rx_items"]] == ["TEST_Claradol 500 mg"], d["rx_items"]
    g = requests.get(f"{API}/consultations/{cid}", headers=H(ctx["doc"]))
    assert g.status_code == 200 and g.json()["current"].get("followup") == "2026-11-26T09:30", g.json()
    # 2e finish même RDV avec un autre client_ref -> 409
    body2 = {**body, "client_ref": str(uuid.uuid4())}
    r2 = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body2)
    assert r2.status_code == 409, r2.text
    # by-appointment -> consultation terminée (ouverture lecture seule depuis l'agenda)
    b = requests.get(f"{API}/consultations/by-appointment/{appt['id']}", headers=H(ctx["doc"]))
    assert b.status_code == 200 and b.json()["id"] == cid


# Compte rendu avec consult_ref sans ordonnance : aucune ordonnance (pas de repli sur celle du jour)
def test_report_consult_ref_without_rx_no_fallback(ctx):
    rid = _report(ctx, ctx["pid"], [], consult_ref=str(uuid.uuid4()))
    d = requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["doc"])).json()
    assert d["rx_items"] == [], d["rx_items"]


# Démo : Mamadou, Ibrahima, Oumar -> aucune allergie connue
@pytest.mark.parametrize("first", ["Mamadou", "Ibrahima", "Oumar"])
def test_demo_no_known_allergy(ctx, first):
    u = db.users.find_one({"name": {"$regex": f"^{first}"}, "role": "patient", "is_demo_data": True}) or db.users.find_one({"name": {"$regex": f"^{first}"}, "role": "patient"})
    assert u, first
    r = requests.get(f"{API}/records/{u['_id']}", headers=H(ctx["doc"]))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("no_known_allergy") is True and not d.get("allergies"), {k: d.get(k) for k in ("allergies", "no_known_allergy")}


# Fin de consultation avec le corps envoyé par le front (toRecordIn sans no_known_allergy) : « Aucune allergie connue » ne doit pas être effacé
def test_finish_keeps_no_known_allergy(ctx):
    pid, appt = _walkin(ctx)
    rec = {"patient_id": pid, "allergies": [], "no_known_allergy": True, "vitals": {}}
    p = requests.put(f"{API}/records", headers=H(ctx["doc"]), json=rec)
    assert p.status_code == 200, p.text
    assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).json()["no_known_allergy"] is True
    front_record = {"patient_id": pid, "allergies": [], "antecedents": "", "treatments": "", "blood_type": None, "vitals": {"temperature": "37"},
                    "pregnant": False, "due_date": None, "breastfeeding": False}
    f = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json={"client_ref": str(uuid.uuid4()), "patient_id": pid, "appointment_id": appt["id"],
                      "record": front_record, "motif": "TEST_nka"})
    assert f.status_code == 200, f.text
    d = requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).json()
    assert d["no_known_allergy"] is True, "no_known_allergy effacé par /consultations/finish (toRecordIn ne l'envoie pas)"
