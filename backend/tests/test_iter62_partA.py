# Iteration 62 – Part A + Part 3 steps 8-10 regression: idempotent client_ref (resume pending), renew/correct/cancel traced,
# /verify states (cancel reason NOT public), manual follow-up booking validation.
# Requires: python tests/iter57_ui_seed.py setup ; python tests/iter57_ui_seed.py token > /tmp/tok.txt
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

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


def events(s, rid):
    return [e["type"] for e in s.get(f"{BASE_URL}/api/prescriptions/{rid}/events").json()["items"]]


def _day(k):
    return (datetime.now(timezone.utc) + timedelta(days=k)).strftime("%Y-%m-%d")


# Part A1 – resume pending: refused first (no signature), then same client_ref → exactly one prescription
def test_01_pending_refused_then_same_ref_single_rx(s):
    ref = uuid.uuid4().hex
    DB.doctors.update_one({"id": SEED["did"]}, {"$unset": {"signature_png": ""}})
    try:
        assert rx(s, client_ref=ref).status_code == 409
    finally:
        DB.doctors.update_one({"id": SEED["did"]}, {"$set": {"signature_png": PNG}})
    a = rx(s, client_ref=ref)
    b = rx(s, client_ref=ref)
    assert a.status_code == 200 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    assert DB.prescriptions.count_documents({"doctor_id": SEED["uid"], "client_ref": ref}) == 1


# Step 8 – renew traced
def test_02_renew(s):
    a = rx(s).json()
    n = rx(s, renew_of=a["id"]).json()
    assert n["id"] != a["id"] and "RENEWED" in events(s, a["id"])


# Step 8 – correct: new version, old REPLACED
def test_03_correct_replaced(s):
    a = rx(s).json()
    b = rx(s, replaces_id=a["id"]).json()
    assert b["version"] == 2 and "CORRECTED" in events(s, a["id"])
    va = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").json()
    assert va["state"] == "REPLACED" and va["valid"] is False and va["replaced_by_code"] == b["code"]
    assert requests.get(f"{BASE_URL}/api/prescriptions/verify/{b['code']}").json()["state"] == "VALID"
    json.dump({"replaced": a["code"], "new": b["code"]}, open("/tmp/iter62_codes.json", "w"))


# Step 8/9 – cancel: reason mandatory, traced, NOT public
def test_04_cancel_reason_private(s):
    a = rx(s).json()
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "   "}).status_code == 422
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={}).status_code == 422
    c = s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "TEST_secret motif dosage"})
    assert c.status_code == 200, c.text
    assert events(s, a["id"])[-1] == "CANCELLED"
    r = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}")
    v = r.json()
    assert v["state"] == "CANCELLED" and v["valid"] is False
    assert "TEST_secret" not in r.text and "cancel_reason" not in v
    # doctor side still sees the reason in his history
    lst = s.get(f"{BASE_URL}/api/prescriptions/{a['id']}/events").json()["items"]
    assert any(e.get("detail") == "TEST_secret motif dosage" for e in lst)
    d = json.load(open("/tmp/iter62_codes.json")) if os.path.exists("/tmp/iter62_codes.json") else {}
    d["cancelled"] = a["code"]
    json.dump(d, open("/tmp/iter62_codes.json", "w"))
    # cancel twice
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "TEST_again motif"}).status_code in (400, 409)


def test_05_verify_unknown_404():
    assert requests.get(f"{BASE_URL}/api/prescriptions/verify/ORD-NOPE0000").status_code == 404


# Step 10 – manual follow-up validation
def test_06_followup_manual_validation(s):
    p = SEED["pid"]
    post = lambda **b: s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": p, "fee_gnf": 0, **b})
    assert post(date=_day(-1), start_time="10:00").status_code == 400
    assert post(date=_day(0), start_time="00:00").status_code == 400
    assert post(date=_day(5), start_time="25:00").status_code == 422
    assert post(date=_day(5), start_time="9h30").status_code == 422
    ok = post(date=_day(21), start_time="16:45")
    assert ok.status_code == 200, ok.text
    assert ok.json()["start_time"] == "16:45" and ok.json()["date"] == _day(21)
    dup = post(date=_day(21), start_time="16:45")
    assert dup.status_code == 409


def test_07_followup_invalid_date_format(s):
    r = s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": SEED["pid"], "fee_gnf": 0, "date": "2099-13-45", "start_time": "10:00"})
    print("invalid date:", r.status_code, r.text[:150])
    assert r.status_code in (400, 422), "Impossible date 2099-13-45 accepted"
