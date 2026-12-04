# Iteration 64 – Part B: consultation versions (revise v2/v3, history, author-only access), cash adjustments,
# prescription correction during edit (new code, old REPLACED, e-mail), report re-validation REPLACED, Pre-B verify/BDPM.
# Requires: python tests/iter57_ui_seed.py setup ; python tests/iter57_ui_seed.py token > /tmp/tok.txt ; run with -n 0
import json
import os
import sys
import uuid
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
TOKEN = open("/tmp/tok.txt").read().strip()
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
ITEM = {"name": "TEST_Amoxicilline 500 mg", "off_catalog": True, "unit": "gélule",
        "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 7}
ST = {}


@pytest.fixture(scope="module")
def s():
    DB.doctors.update_one({"id": SEED["did"]}, {"$set": {"signature_png": PNG, "onmg_number": "TEST-ONMG-57"}})
    x = requests.Session()
    x.cookies.set("access_token", TOKEN)
    return x


@pytest.fixture(scope="module")
def other():
    # Second TEST doctor (cleaned at module end)
    now = datetime.now(timezone.utc).isoformat()
    tag = uuid.uuid4().hex[:6]
    em = f"test_iter64_doc2_{tag}@example.com"
    uid = DB.users.insert_one({"email": em, "name": f"Dr TEST_OTHER {tag}", "role": "doctor", "mfa_enabled": True,
                               "token_version": 0, "account_status": "ACTIVE", "created_at": now}).inserted_id
    did = f"test-iter64-doc2-{tag}"
    DB.doctors.insert_one({"id": did, "user_id": str(uid), "name": "Dr TEST_OTHER", "specialty": "Test", "status": "ACTIVE",
                           "is_verified_by_admin": True, "onmg_number": "TEST-ONMG-64"})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(uid), em, "doctor", 0))
    yield x
    DB.subscriptions.delete_many({"$or": [{"user_id": str(uid)}, {"owner_id": str(uid)}, {"doctor_user_id": str(uid)}]})
    DB.doctors.delete_one({"id": did})
    DB.users.delete_one({"_id": uid})


@pytest.fixture(scope="module")
def pat():
    p = DB.users.find_one({"_id": ObjectId(SEED["pid"])})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(SEED["pid"], p["email"], "patient", 0))
    return x


def rec(**vit):
    return {"patient_id": SEED["pid"], "vitals": vit}


def make_appt():
    aid = f"test-appt-{uuid.uuid4().hex[:8]}"
    DB.appointments.insert_one({"id": aid, "doctor_id": SEED["did"], "patient_id": SEED["pid"], "patient_name": SEED["pname"],
                                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "start_time": "08:00", "end_time": "08:15",
                                "status": "ARRIVED", "fee_gnf": 100000, "created_at": datetime.now(timezone.utc).isoformat()})
    return aid


def rx(s, **kw):
    body = {"patient_id": SEED["pid"], "patient_name": SEED["pname"], "items": [ITEM], "client_ref": uuid.uuid4().hex, **kw}
    r = s.post(f"{BASE_URL}/api/prescriptions", json=body)
    assert r.status_code == 200, r.text
    return {**r.json(), "client_ref": body["client_ref"]}


def journal_cash():
    j = DB.daily_cash_journals.find_one({"doctor_id": SEED["did"], "date": datetime.now(timezone.utc).strftime("%Y-%m-%d")})
    return (j or {}).get("total_cash", 0)


# Finish consultation with appointment + rx + report (consult_ref), then pay cash
def test_01_finish_and_pay(s):
    aid = make_appt()
    r1 = rx(s)
    cref = uuid.uuid4().hex
    rep = s.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": SEED["pid"], "kind": "compte_rendu", "use_ai": False,
                                                        "motif": "TEST_motif v1", "consult_ref": cref})
    if rep.status_code != 200:
        rep = s.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": SEED["pid"], "kind": "CR_CONSULTATION", "use_ai": False,
                                                            "motif": "TEST_motif v1", "consult_ref": cref})
    assert rep.status_code == 200, rep.text
    rep = rep.json()
    v = s.post(f"{BASE_URL}/api/reports/{rep['id']}/validate")
    assert v.status_code == 200, v.text
    f = s.post(f"{BASE_URL}/api/consultations/finish", json={
        "client_ref": cref, "patient_id": SEED["pid"], "appointment_id": aid, "record": rec(poids="70", temperature="37.2"),
        "motif": "TEST_motif v1", "note": "TEST_note v1", "diagnosis": "TEST_diag v1", "rx_client_refs": [r1["client_ref"]]})
    assert f.status_code == 200, f.text
    c = f.json()
    assert c["version"] == 1 and c["appointment_id"] == aid
    j0 = journal_cash()
    pay = s.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": SEED["did"], "amount_gnf": 100000, "amount_received_gnf": 100000,
                                                       "patient_name": SEED["pname"], "patient_id": SEED["pid"], "appointment_id": aid})
    assert pay.status_code == 200, pay.text
    assert journal_cash() - j0 == 100000
    ST.update(cid=c["id"], aid=aid, cref=cref, rx1=r1, rep=v.json(), inv=pay.json(), j0=j0)


# List / by-appointment / get endpoints
def test_02_get_endpoints(s):
    lst = s.get(f"{BASE_URL}/api/consultations/patient/{SEED['pid']}").json()["items"]
    assert any(i["id"] == ST["cid"] for i in lst)
    b = s.get(f"{BASE_URL}/api/consultations/by-appointment/{ST['aid']}")
    assert b.status_code == 200 and b.json()["id"] == ST["cid"]
    g = s.get(f"{BASE_URL}/api/consultations/{ST['cid']}").json()
    cur = g["current"]
    assert cur["motif"] == "TEST_motif v1" and cur["diagnosis"] == "TEST_diag v1"
    assert cur["vitals"].get("poids") == "70"
    assert cur["prescriptions"][0]["code"] == ST["rx1"]["code"]
    assert cur["report"] and cur["report"]["id"] == ST["rep"]["id"]
    assert cur["payment"]["total_gnf"] == 100000


# Another doctor: 404 on get / revise / versions / by-appointment
def test_03_other_doctor_404(other):
    assert other.get(f"{BASE_URL}/api/consultations/{ST['cid']}").status_code == 404
    r = other.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise",
                   json={"reason_kind": "SAISIE", "record": rec(), "motif": "hack"})
    assert r.status_code in (403, 404), r.text
    assert other.get(f"{BASE_URL}/api/consultations/{ST['cid']}/versions").status_code == 404
    assert other.get(f"{BASE_URL}/api/consultations/by-appointment/{ST['aid']}").status_code == 404


# Validation: AUTRE without text → 422; patient mismatch → 400; bad reason → 422
def test_04_validation(s):
    u = f"{BASE_URL}/api/consultations/{ST['cid']}/revise"
    r = s.post(u, json={"reason_kind": "AUTRE", "reason_text": "  ", "record": rec()})
    assert r.status_code == 422
    r = s.post(u, json={"reason_kind": "SAISIE", "record": {"patient_id": "000000000000000000000000"}})
    assert r.status_code == 400
    assert s.post(u, json={"reason_kind": "XXX", "record": rec()}).status_code == 422
    assert DB.consultations.find_one({"id": ST["cid"]})["version"] == 1


# Revise #1: rx correction (new code), amount higher → COMPLEMENT, report edited & revalidated
def test_05_revise_v2(s):
    r2 = rx(s, replaces_id=ST["rx1"]["id"])
    assert r2["code"] != ST["rx1"]["code"]
    rep_id = ST["rep"]["id"]
    up = s.put(f"{BASE_URL}/api/reports/{rep_id}", json={"sections": [{"title": "Conclusion", "content": "TEST_v2"}]})
    assert up.status_code == 200 and up.json()["version"] == 2
    assert s.post(f"{BASE_URL}/api/reports/{rep_id}/validate").status_code == 200
    r = s.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json={
        "reason_kind": "TRAITEMENT", "record": rec(poids="71"), "motif": "TEST_motif v2", "note": "TEST_note v2",
        "diagnosis": "TEST_diag v2", "rx_client_refs": [r2["client_ref"]], "amount_gnf": 150000})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["version"] == 2 and d["modified_reason"].startswith("Erreur de traitement")
    assert d["adjustment"]["kind"] == "COMPLEMENT" and d["adjustment"]["amount_gnf"] == 50000
    assert d["adjustment"]["reference"].startswith("ADJ-")
    assert len(d["emailed"]) == 1 and d["emailed"][0]["code"] == r2["code"]
    print("emailed:", d["emailed"])
    assert [p["code"] for p in d["current"]["prescriptions"]] == [r2["code"]]
    ST.update(rx2=r2, rep_codes=[ST["rep"]["signature_hash"][:8]])


# Revise #2: AUTRE with text, amount lower → REMBOURSEMENT
def test_06_revise_v3(s):
    r = s.post(f"{BASE_URL}/api/consultations/{ST['cid']}/revise", json={
        "reason_kind": "AUTRE", "reason_text": "TEST_raison libre", "record": rec(poids="72"), "motif": "TEST_motif v3",
        "note": "TEST_note v3", "diagnosis": "TEST_diag v3", "rx_client_refs": [ST["rx2"]["client_ref"]], "amount_gnf": 80000})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["version"] == 3 and d["modified_reason"] == "Autre : TEST_raison libre"
    assert d["adjustment"]["kind"] == "REMBOURSEMENT" and d["adjustment"]["amount_gnf"] == -70000
    assert d["emailed"] == []  # no new rx


# Versions history: v1 initial, v2, v3; patient may read; read_only
def test_07_versions(s, pat):
    v = s.get(f"{BASE_URL}/api/consultations/{ST['cid']}/versions").json()
    assert v["read_only"] is True
    assert [i["version"] for i in v["items"]] == [1, 2, 3]
    assert v["items"][0]["reason"] == "Version initiale" and v["items"][0]["snapshot"]["motif"] == "TEST_motif v1"
    assert v["items"][1]["reason"].startswith("Erreur de traitement") and v["items"][1]["snapshot"]["motif"] == "TEST_motif v2"
    assert v["items"][2]["reason"] == "Autre : TEST_raison libre" and v["items"][2]["snapshot"]["diagnosis"] == "TEST_diag v3"
    assert all(i["author"] for i in v["items"])
    pv = pat.get(f"{BASE_URL}/api/consultations/{ST['cid']}/versions")
    assert pv.status_code == 200 and len(pv.json()["items"]) == 3
    # no modify/delete API
    for m in ("put", "patch", "delete"):
        assert getattr(s, m)(f"{BASE_URL}/api/consultations/{ST['cid']}/versions").status_code in (404, 405)


# Clinical note in DMP shows latest version only
def test_08_record_note(s):
    notes = s.get(f"{BASE_URL}/api/records/{SEED['pid']}").json().get("clinical_notes", [])
    mine = [n for n in notes if n.get("client_ref") == ST["cref"]]
    assert len(mine) == 1 and mine[0]["version"] == 3 and mine[0]["modified_at"]
    assert mine[0]["motif"] == "TEST_motif v3"


# Cash: original invoice untouched, journal total = final amount
def test_09_cash(s):
    inv = DB.invoices.find_one({"id": ST["inv"]["id"]})
    assert inv["amount_gnf"] == 100000 and inv.get("kind") in (None, "PAIEMENT")
    adj = list(DB.invoices.find({"appointment_id": ST["aid"], "reference": {"$regex": "^ADJ-"}}))
    assert sorted(a["amount_gnf"] for a in adj) == [-70000, 50000]
    assert journal_cash() - ST["j0"] == 80000


# /verifier: old rx REPLACED, new valid; old report code REPLACED; initials only
def test_10_verify(s):
    o = requests.get(f"{BASE_URL}/api/prescriptions/verify/{ST['rx1']['code']}").json()
    n = requests.get(f"{BASE_URL}/api/prescriptions/verify/{ST['rx2']['code']}").json()
    print(o)
    assert o.get("state") == "REPLACED"
    assert n.get("state") == "VALID"
    assert "patient_name" not in o and o["patient_initials"] == "K. T." and o["patient_birth_year"] == "1985"
    rv = requests.get(f"{BASE_URL}/api/reports/verify/{ST['rep_codes'][0]}").json()
    assert rv["state"] == "REPLACED"


# BDPM: Acular not truncated (catalog)
def test_11_bdpm_acular(s):
    r = s.get(f"{BASE_URL}/api/drugs/catalog")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    ac = [d for d in items if "acular" in json.dumps(d, ensure_ascii=False).lower()]
    print(ac[:2])
    assert ac and all(d.get("brand_name", d.get("brand", "")) != "Acular 0" for d in ac)
    assert any("0,5" in json.dumps(d, ensure_ascii=False) for d in ac)
