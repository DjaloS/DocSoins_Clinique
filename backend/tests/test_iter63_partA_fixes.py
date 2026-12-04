# Iteration 63 – Part A retest: correction via resumed pending (same client_ref + replaces_id), /document of replaced rx,
# history fields (superseded_by / cancel_reason), followup/book impossible date → 400 without orphan slot.
# Requires: python tests/iter57_ui_seed.py setup ; python tests/iter57_ui_seed.py token > /tmp/tok.txt
import json
import os
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
SEED = json.load(open("/tmp/iter57_ui.json"))
TOKEN = open("/tmp/tok.txt").read().strip()
load_dotenv("/app/backend/.env")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
ITEM = {"name": "TEST_Amoxicilline 500 mg", "off_catalog": True, "unit": "gélule",
        "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 7}


@pytest.fixture(scope="module")
def s():
    DB.doctors.update_one({"id": SEED["did"]}, {"$set": {"signature_png": PNG, "onmg_number": "TEST-ONMG-57"}})
    x = requests.Session()
    x.cookies.set("access_token", TOKEN)
    return x


def rx(s, **kw):
    body = {"patient_id": SEED["pid"], "patient_name": SEED["pname"], "items": [ITEM], "client_ref": uuid.uuid4().hex, **kw}
    return s.post(f"{BASE_URL}/api/prescriptions", json=body)


# Correction pending (refused: no signature) then resumed with same client_ref + replaces_id → single v2, old REPLACED
def test_01_pending_correction_resume(s):
    a = rx(s).json()
    doc = s.get(f"{BASE_URL}/api/prescriptions/{a['id']}/document")
    assert doc.status_code == 200 and doc.json()["id"] == a["id"] and doc.json()["code"] == a["code"] and doc.json()["version"] == 1
    ref = uuid.uuid4().hex
    DB.doctors.update_one({"id": SEED["did"]}, {"$unset": {"signature_png": ""}})
    try:
        assert rx(s, client_ref=ref, replaces_id=a["id"]).status_code == 409
    finally:
        DB.doctors.update_one({"id": SEED["did"]}, {"$set": {"signature_png": PNG}})
    b1 = rx(s, client_ref=ref, replaces_id=a["id"])
    b2 = rx(s, client_ref=ref, replaces_id=a["id"])
    assert b1.status_code == 200 and b2.status_code == 200, b1.text
    assert b1.json()["id"] == b2.json()["id"] and b1.json()["version"] == 2
    assert DB.prescriptions.count_documents({"doctor_id": SEED["uid"], "client_ref": ref}) == 1
    hist = {r["id"]: r for r in s.get(f"{BASE_URL}/api/prescriptions/patient/{SEED['pid']}").json()["items"]}
    assert hist[a["id"]]["superseded_by"] == b1.json()["id"]
    valid = [r for r in hist.values() if r["status"] not in ("CANCELLED", "REPLACED") and r["id"] in (a["id"], b1.json()["id"])]
    assert len(valid) == 1 and valid[0]["id"] == b1.json()["id"]


# Cancelled rx exposes cancel_reason to the doctor history (not public)
def test_02_cancel_reason_in_history(s):
    a = rx(s).json()
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "TEST_motif erreur dose"}).status_code == 200
    hist = {r["id"]: r for r in s.get(f"{BASE_URL}/api/prescriptions/patient/{SEED['pid']}").json()["items"]}
    assert hist[a["id"]]["cancel_reason"] == "TEST_motif erreur dose" and not hist[a["id"]].get("superseded_by")
    assert "TEST_motif" not in requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").text


@pytest.mark.parametrize("date", ["2099-13-45", "2099-02-30", "2099/01/10", "abc"])
def test_03_followup_impossible_date_400_no_orphan(s, date):
    before = DB.slots.count_documents({"doctor_id": SEED["did"]})
    r = s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": SEED["pid"], "fee_gnf": 0, "date": date, "start_time": "10:00"})
    assert r.status_code in (400, 422), r.text
    if date == "2099-13-45":
        assert r.status_code == 400 and "invalide" in r.json().get("detail", "")
    assert DB.slots.count_documents({"doctor_id": SEED["did"]}) == before
