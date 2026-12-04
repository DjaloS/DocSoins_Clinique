# Iteration 66 – permanent TEST- accounts (JWT, hidden from directory), Part B retest (edit-mode cashier link, base_version 409),
# Part C compte rendu backend (prefill Traitement from signed rx, one report per consult_ref).
# Uses permanent accounts from tests/test_accounts.py. Run with -n 0. Never deletes the TEST- accounts.
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402
import test_accounts as TA  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ACC = TA.setup()
PID = ACC["patient"]["uid"]
DID = "TEST-doctor"
ITEM = {"name": "TEST_Amoxicilline 500 mg", "off_catalog": True, "unit": "gélule",
        "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 7}
ST = {"appts": [], "consults": [], "rx": [], "reports": [], "share": False}


def sess(role):
    u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


@pytest.fixture(scope="module", autouse=True)
def setup_cleanup():
    if not DB.record_shares.find_one({"patient_id": PID, "doctor_id": DID, "active": True}):
        DB.record_shares.insert_one({"patient_id": PID, "doctor_id": DID, "active": True, "basis": "share", "is_test": True,
                                     "created_at": datetime.now(timezone.utc).isoformat()})
        ST["share"] = True
    yield
    DB.appointments.delete_many({"id": {"$in": ST["appts"]}})
    DB.invoices.delete_many({"appointment_id": {"$in": ST["appts"]}})
    DB.consultations.delete_many({"id": {"$in": ST["consults"]}})
    DB.consultation_versions.delete_many({"consultation_id": {"$in": ST["consults"]}})
    DB.prescriptions.delete_many({"client_ref": {"$in": ST["rx"]}})
    DB.medical_reports.delete_many({"id": {"$in": ST["reports"]}})
    if ST["share"]:
        DB.record_shares.delete_many({"patient_id": PID, "doctor_id": DID, "is_test": True})


@pytest.fixture(scope="module")
def doc():
    return sess("doctor")


def make_appt():
    aid = f"test66-appt-{uuid.uuid4().hex[:8]}"
    DB.appointments.insert_one({"id": aid, "doctor_id": DID, "patient_id": PID, "patient_name": TA.ACCOUNTS["patient"][1],
                                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "start_time": "09:00", "end_time": "09:15",
                                "status": "ARRIVED", "fee_gnf": 100000, "created_at": datetime.now(timezone.utc).isoformat()})
    ST["appts"].append(aid)
    return aid


def finish(s, aid, refs=None):
    cref = uuid.uuid4().hex
    r = s.post(f"{BASE_URL}/api/consultations/finish", json={
        "client_ref": cref, "patient_id": PID, "appointment_id": aid, "record": {"patient_id": PID, "vitals": {"poids": "70"}},
        "motif": "TEST66 motif", "note": "TEST66 note", "diagnosis": "TEST66 diag", "rx_client_refs": refs or []})
    assert r.status_code == 200, r.text
    ST["consults"].append(r.json()["id"])
    return r.json(), cref


# Accounts: JWT tokens work for all 4 roles
@pytest.mark.parametrize("role,exp", [("doctor", "doctor"), ("doctor2", "doctor"), ("secretary", "secretary"), ("patient", "patient")])
def test_01_tokens(role, exp):
    r = sess(role).get(f"{BASE_URL}/api/auth/me")
    assert r.status_code == 200, r.text
    d = r.json()
    d = d.get("user", d)
    assert d["role"] == exp and d["email"] == TA.ACCOUNTS[role][0]


# Accounts: TEST-doctor hidden from public directory even when it has a schedule
def test_02_hidden_from_directory():
    prev = DB.doctors.find_one({"id": DID}, {"schedule": 1}).get("schedule")
    DB.doctors.update_one({"id": DID}, {"$set": {"schedule": {"days": {"1": [{"start": "08:00", "end": "12:00"}]}}}})
    try:
        r = requests.get(f"{BASE_URL}/api/doctors")
        assert r.status_code == 200
        data = r.json()
        items = data if isinstance(data, list) else data.get("items", data.get("doctors", []))
        ids = [d.get("id") for d in items]
        assert DID not in ids and "TEST-doctor2" not in ids
        assert not any("TEST-" in (d.get("name") or "") for d in items)
    finally:
        DB.doctors.update_one({"id": DID}, {"$set": {"schedule": prev}} if prev else {"$unset": {"schedule": ""}})


# Part B (a): consult finished unpaid -> appointment COMPLETED; cash payment with that appointment_id marks it PAID + snapshot
def test_03_pay_completed_appt(doc):
    aid = make_appt()
    c, _ = finish(doc, aid)
    a = DB.appointments.find_one({"id": aid})
    assert a["status"] == "COMPLETED" and a.get("payment_status") != "PAID"
    g = doc.get(f"{BASE_URL}/api/consultations/{c['id']}").json()
    assert g.get("appointment_id") == aid
    assert g["current"]["payment"]["total_gnf"] == 0
    pay = doc.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": 100000, "amount_received_gnf": 100000,
                                                         "patient_name": TA.ACCOUNTS["patient"][1], "patient_id": PID, "appointment_id": aid})
    assert pay.status_code == 200, pay.text
    assert DB.appointments.find_one({"id": aid})["payment_status"] == "PAID"
    ST["cid"], ST["aid"] = c["id"], aid
    # snapshot of a revise shows the payment
    r = doc.post(f"{BASE_URL}/api/consultations/{c['id']}/revise", json={"reason_kind": "SAISIE", "base_version": 1,
                 "record": {"patient_id": PID, "vitals": {"poids": "70"}}, "motif": "TEST66 v2", "note": "n", "diagnosis": "d"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2 and r.json()["current"]["payment"]["total_gnf"] == 100000


# Part B (c): stale base_version -> 409 with message
def test_04_stale_base_version(doc):
    r = doc.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json={"reason_kind": "SAISIE", "base_version": 1,
                 "record": {"patient_id": PID, "vitals": {}}, "motif": "TEST66 stale"})
    assert r.status_code == 409
    assert "Cette consultation vient d'être modifiée" in r.json()["detail"]
    assert DB.consultations.find_one({"id": ST["cid"]})["version"] == 2


# Part B (c): two tabs with same base_version: first 200, second 409; no v4
def test_05_two_tabs(doc):
    t1, t2 = sess("doctor"), sess("doctor")
    body = lambda m: {"reason_kind": "SAISIE", "base_version": 2, "record": {"patient_id": PID, "vitals": {}}, "motif": m}  # noqa: E731
    r1 = t1.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json=body("TEST66 tab1"))
    r2 = t2.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json=body("TEST66 tab2"))
    assert r1.status_code == 200 and r1.json()["version"] == 3
    assert r2.status_code == 409, r2.text
    c = DB.consultations.find_one({"id": ST["cid"]})
    assert c["version"] == 3
    vers = sorted(v["version"] for v in DB.consultation_versions.find({"consultation_id": ST["cid"]}))
    assert vers == [1, 2, 3]
    assert doc.get(f"{BASE_URL}/api/consultations/{ST['cid']}").json()["current"]["motif"] == "TEST66 tab1"


# Part B: other doctor cannot revise
def test_06_other_doctor(doc):
    r = sess("doctor2").post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json={"reason_kind": "SAISIE", "base_version": 3,
                             "record": {"patient_id": PID, "vitals": {}}, "motif": "x"})
    assert r.status_code in (403, 404)


# Part C: manual draft prefills Traitement section from signed rx (rx_client_refs) and from treatment text
def test_07_report_treatment_prefill(doc):
    cref = uuid.uuid4().hex
    ST["rx"].append(cref)
    rx = doc.post(f"{BASE_URL}/api/prescriptions", json={"patient_id": PID, "patient_name": TA.ACCOUNTS["patient"][1], "items": [ITEM], "client_ref": cref})
    assert rx.status_code == 200, rx.text
    r = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "TEST66 motif",
                 "note": "TEST66 histoire", "rx_client_refs": [cref], "consult_ref": uuid.uuid4().hex})
    assert r.status_code == 200, r.text
    ST["reports"].append(r.json()["id"])
    secs = r.json()["sections"]
    titles = [s["title"] for s in secs]
    print("titles", titles)
    assert any("anamn" in t.lower() for t in titles), titles
    ST["secs07"] = secs


# Part C: the 'Traitement' section (not 'Conduite à tenir') receives the signed rx; rx not duplicated elsewhere
def test_07b_rx_lands_in_traitement():
    secs = ST["secs07"]
    tr = [s for s in secs if s["title"].lower().startswith("traitement")]
    assert tr and "TEST_Amoxicilline" in tr[0]["content"], secs


# Part C: treatment text fallback (no rx refs)
def test_07c_treatment_text(doc):
    r2 = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "m",
                  "treatment": "TEST66 Paracetamol 1g", "consult_ref": uuid.uuid4().hex})
    assert r2.status_code == 200
    ST["reports"].append(r2.json()["id"])
    tr2 = [s for s in r2.json()["sections"] if "traitement" in s["title"].lower()]
    assert tr2 and "TEST66 Paracetamol" in tr2[0]["content"]


# Part C: server-side idempotence of /reports/draft per consult_ref (documents behaviour; UI guards client-side)
def test_08_draft_same_consult_ref(doc):
    cref = uuid.uuid4().hex
    ids = []
    for _ in range(2):
        r = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "TEST66 dup", "consult_ref": cref})
        assert r.status_code == 200
        ids.append(r.json()["id"])
        ST["reports"].append(r.json()["id"])
    n = DB.medical_reports.count_documents({"consult_ref": cref})
    print("reports for same consult_ref:", n)
    assert n == 1, f"server allows {n} reports for one consult_ref (no server-side dedupe)"
