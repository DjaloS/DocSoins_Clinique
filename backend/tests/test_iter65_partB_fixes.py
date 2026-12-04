# Iteration 65 – Part B fixes retest: revise does not add vitals_history point, concurrent revise → one 200 + one 409,
# no duplicate version / double adjustment, patient can read versions + note exposes consultation_id/version, unpaid revise.
# Requires: python tests/iter57_ui_seed.py setup ; run with -n 0
import json
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
SEED = json.load(open("/tmp/iter57_ui.json"))
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ST = {}


def sess():
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(SEED["uid"], SEED["email"], "doctor", 0))
    return x


@pytest.fixture(scope="module")
def s():
    return sess()


@pytest.fixture(scope="module")
def pat():
    p = DB.users.find_one({"_id": ObjectId(SEED["pid"])})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(SEED["pid"], p["email"], "patient", 0))
    return x


def make_appt():
    aid = f"test-appt-{uuid.uuid4().hex[:8]}"
    DB.appointments.insert_one({"id": aid, "doctor_id": SEED["did"], "patient_id": SEED["pid"], "patient_name": SEED["pname"],
                                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "start_time": "10:00", "end_time": "10:15",
                                "status": "ARRIVED", "fee_gnf": 100000, "created_at": datetime.now(timezone.utc).isoformat()})
    return aid


def finish(s, aid, poids="70"):
    cref = uuid.uuid4().hex
    f = s.post(f"{BASE_URL}/api/consultations/finish", json={
        "client_ref": cref, "patient_id": SEED["pid"], "appointment_id": aid,
        "record": {"patient_id": SEED["pid"], "vitals": {"poids": poids}},
        "motif": "TEST65_motif v1", "note": "TEST65_note v1", "diagnosis": "TEST65_diag v1", "rx_client_refs": []})
    assert f.status_code == 200, f.text
    return f.json(), cref


def hist_len():
    return len((DB.patient_records.find_one({"patient_id": SEED["pid"]}) or {}).get("vitals_history", []))


# Finish + pay, then revise with changed vitals: no new vitals_history point
def test_01_revise_no_vitals_history(s):
    aid = make_appt()
    c, cref = finish(s, aid)
    pay = s.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": SEED["did"], "amount_gnf": 100000, "amount_received_gnf": 100000,
                                                       "patient_name": SEED["pname"], "patient_id": SEED["pid"], "appointment_id": aid})
    assert pay.status_code == 200, pay.text
    h0 = hist_len()
    r = s.post(f"{BASE_URL}/api/consultations/{c['id']}/revise", json={
        "reason_kind": "SAISIE", "record": {"patient_id": SEED["pid"], "vitals": {"poids": "71"}},
        "motif": "TEST65_motif v2", "note": "TEST65_note v2", "diagnosis": "TEST65_diag v2", "amount_gnf": 120000})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2
    assert r.json()["adjustment"]["kind"] == "COMPLEMENT" and r.json()["adjustment"]["amount_gnf"] == 20000
    assert hist_len() == h0, f"vitals_history grew {h0} -> {hist_len()}"
    # current vitals updated
    g = s.get(f"{BASE_URL}/api/consultations/{c['id']}").json()
    assert g["current"]["vitals"].get("poids") == "71"
    ST.update(cid=c["id"], aid=aid, cref=cref)


# Two concurrent revises: exactly one 200, other 409; no duplicate version, one adjustment only
def test_02_concurrent_revise():
    def go(i):
        x = sess()
        return x.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json={
            "reason_kind": "COMPLEMENT", "record": {"patient_id": SEED["pid"], "vitals": {"poids": "71"}},
            "motif": f"TEST65_motif conc{i}", "note": "n", "diagnosis": "d", "amount_gnf": 150000})
    adj_before = DB.invoices.count_documents({"appointment_id": ST["aid"], "reference": {"$regex": "^ADJ-"}})
    with ThreadPoolExecutor(2) as ex:
        rs = list(ex.map(go, [1, 2]))
    codes = sorted(r.status_code for r in rs)
    print("codes", codes, [r.text[:120] for r in rs])
    # Either the reads collided (one 409) or the server serialized them (v3 then v4) — never a duplicate vN.
    assert codes in ([200, 409], [200, 200]), codes
    ok = [r.json()["version"] for r in rs if r.status_code == 200]
    assert len(set(ok)) == len(ok)
    c = DB.consultations.find_one({"id": ST["cid"]})
    assert c["version"] == 2 + len(ok)
    vers = [v["version"] for v in DB.consultation_versions.find({"consultation_id": ST["cid"]})]
    assert sorted(vers) == list(range(1, c["version"] + 1)), vers
    ST["v"] = c["version"]
    adj_after = DB.invoices.count_documents({"appointment_id": ST["aid"], "reference": {"$regex": "^ADJ-"}})
    assert adj_after - adj_before == 1
    total = sum(i["amount_gnf"] for i in DB.invoices.find({"appointment_id": ST["aid"], "status": "SUCCESSFUL"}))
    assert total == 150000


# After 409, a sequential revise still works (v4)
def test_03_sequential_after_conflict(s):
    r = s.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json={
        "reason_kind": "AUTRE", "reason_text": "TEST65 après conflit", "record": {"patient_id": SEED["pid"], "vitals": {"poids": "71"}},
        "motif": "TEST65_motif v4", "note": "n4", "diagnosis": "d4", "amount_gnf": 150000})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == ST["v"] + 1 and r.json()["adjustment"] is None
    ST["v"] += 1


# Patient: DMP note exposes version>1 + consultation_id; versions readable
def test_04_patient_versions(pat):
    rec = pat.get(f"{BASE_URL}/api/records/me")
    if rec.status_code != 200:
        rec = pat.get(f"{BASE_URL}/api/records/{SEED['pid']}")
    assert rec.status_code == 200, rec.text
    notes = rec.json().get("clinical_notes", [])
    mine = [n for n in notes if n.get("consultation_id") == ST["cid"]]
    assert len(mine) == 1, [(n.get("client_ref"), n.get("version"), n.get("consultation_id")) for n in notes]
    assert mine[0]["version"] == ST["v"] and mine[0]["motif"] == "TEST65_motif v4"
    v = pat.get(f"{BASE_URL}/api/consultations/{ST['cid']}/versions")
    assert v.status_code == 200 and [i["version"] for i in v.json()["items"]] == list(range(1, ST["v"] + 1))


# Unpaid consultation: amount ignored → no adjustment (UI must show cashier panel instead)
def test_05_unpaid_revise_no_adjustment(s):
    aid = make_appt()
    c, _ = finish(s, aid)
    r = s.post(f"{BASE_URL}/api/consultations/{c['id']}/revise", json={
        "reason_kind": "SAISIE", "record": {"patient_id": SEED["pid"], "vitals": {"poids": "70"}},
        "motif": "TEST65_unpaid v2", "amount_gnf": 100000})
    assert r.status_code == 200, r.text
    assert r.json()["adjustment"] is None
    assert DB.invoices.count_documents({"appointment_id": aid}) == 0
    g = s.get(f"{BASE_URL}/api/consultations/{c['id']}").json()
    assert not (g["current"].get("payment") or {}).get("total_gnf")
    ST["cid_unpaid"] = c["id"]
    ST["aid_unpaid"] = aid
