# Iteration 61 – PART 3 retest: signature guard (step 5), share EMAIL (6), cancel reason + events (8), verify states (9), manual follow-up booking (10)
# Requires: python tests/iter57_ui_seed.py setup ; token > /tmp/tok.txt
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
ITEM = {"name": "TEST_Paracetamol 500 mg", "off_catalog": True, "unit": "comprimé",
        "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 5}


@pytest.fixture(scope="module")
def s():
    x = requests.Session()
    x.cookies.set("access_token", TOKEN)
    return x


def rx(s, **kw):
    body = {"patient_id": SEED["pid"], "patient_name": SEED["pname"], "items": [ITEM], "client_ref": uuid.uuid4().hex, **kw}
    return s.post(f"{BASE_URL}/api/prescriptions", json=body)


def events(s, rid):
    r = s.get(f"{BASE_URL}/api/prescriptions/{rid}/events")
    assert r.status_code == 200, r.text
    return r.json()["items"]


# Step 5 – signature guard
def test_01_rx_refused_without_signature(s):
    DB.doctors.update_one({"id": SEED["did"]}, {"$unset": {"signature_png": ""}})
    r = rx(s)
    assert r.status_code == 409, r.text
    assert "signature" in r.json()["detail"].lower() and "Mon cabinet" in r.json()["detail"]


def test_02_rx_refused_without_onmg(s):
    DB.doctors.update_one({"id": SEED["did"]}, {"$set": {"signature_png": PNG, "onmg_number": ""}})
    try:
        r = rx(s)
        assert r.status_code == 409, r.text
    finally:
        DB.doctors.update_one({"id": SEED["did"]}, {"$set": {"onmg_number": "TEST-ONMG-57"}})


def test_03_rx_ok_with_both_and_issued_event(s):
    r = rx(s)
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["status"] == "ISSUED"
    ev = events(s, a["id"])
    assert [e["type"] for e in ev] == ["ISSUED"]
    d = s.get(f"{BASE_URL}/api/prescriptions/{a['id']}/document").json()
    assert d["doctor"]["signature"].startswith("data:image/png") and d["doctor"]["onmg_number"] == "TEST-ONMG-57"


# Step 6 – share EMAIL
def test_04_share_email(s):
    a = rx(s).json()
    r = s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/share", json={"channel": "EMAIL"})
    print("share EMAIL:", r.status_code, r.text[:200])
    assert r.status_code == 200
    assert r.json()["channel"] == "EMAIL"
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/share", json={"channel": "FAX"}).status_code == 422


# Step 8 – cancel requires reason, events traced
def test_05_cancel_requires_reason_and_traced(s):
    a = rx(s).json()
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel").status_code == 422
    assert s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "abc"}).status_code == 422
    ws = s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "      "})
    print("whitespace reason:", ws.status_code, ws.text[:150])
    c = s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/cancel", json={"reason": "TEST_erreur de dosage"})
    if ws.status_code == 200:
        pytest.fail("Whitespace-only reason accepted by /cancel (min_length counts spaces, then stripped to '')")
    assert c.status_code == 200, c.text
    ev = events(s, a["id"])
    assert [e["type"] for e in ev] == ["ISSUED", "CANCELLED"]
    assert ev[1]["detail"] == "TEST_erreur de dosage"
    v = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").json()
    assert v["state"] == "CANCELLED" and v["valid"] is False and v["cancel_reason"] == "TEST_erreur de dosage"


def test_06_correct_and_verify_replaced(s):
    a = rx(s).json()
    b = rx(s, replaces_id=a["id"]).json()
    assert b["version"] == 2
    ev = events(s, a["id"])
    assert "CORRECTED" in [e["type"] for e in ev]
    assert b["code"] in next(e for e in ev if e["type"] == "CORRECTED")["detail"]
    va = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").json()
    assert va["state"] == "REPLACED" and va["replaced_by_code"] == b["code"] and va["valid"] is False
    vb = requests.get(f"{BASE_URL}/api/prescriptions/verify/{b['code'][4:12]}").json()
    assert vb["state"] == "VALID" and vb["valid"] is True and vb["code"] == b["code"]
    open("/tmp/iter61_codes.json", "w").write(json.dumps({"replaced": a["code"], "new": b["code"]}))


def test_07_renew_traced_on_source(s):
    a = rx(s).json()
    n = rx(s, renew_of=a["id"])
    assert n.status_code == 200
    ev = events(s, a["id"])
    ren = [e for e in ev if e["type"] == "RENEWED"]
    assert ren and n.json()["code"] in ren[0]["detail"]


def test_08_verify_expired(s):
    a = rx(s).json()
    DB.prescriptions.update_one({"id": a["id"]}, {"$set": {"valid_until": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
    v = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").json()
    assert v["state"] == "EXPIRED" and v["valid"] is False
    open("/tmp/iter61_codes_exp.txt", "w").write(a["code"])


def test_09_events_forbidden_other_doctor(s):
    a = rx(s).json()
    anon = requests.get(f"{BASE_URL}/api/prescriptions/{a['id']}/events")
    assert anon.status_code in (401, 403)
    assert s.get(f"{BASE_URL}/api/prescriptions/nonexistent-id/events").status_code == 404


def test_10_renew_of_foreign_id_not_validated(s):
    # renew_of is not ownership-checked: an event can be written onto any prescription id
    fake = f"TEST_foreign_{uuid.uuid4().hex[:6]}"
    r = rx(s, renew_of=fake)
    n = DB.prescription_events.count_documents({"prescription_id": fake})
    DB.prescription_events.delete_many({"prescription_id": fake})
    print("renew_of foreign:", r.status_code, "events written:", n)
    assert n == 0, "renew_of is not validated: RENEWED event written on an arbitrary/foreign prescription id"


# Step 10 – manual follow-up booking
def _day(k):
    return (datetime.now(timezone.utc) + timedelta(days=k)).strftime("%Y-%m-%d")


def test_11_followup_manual_book(s):
    body = {"patient_id": SEED["pid"], "date": _day(20), "start_time": "07:15", "fee_gnf": 0}
    r = s.post(f"{BASE_URL}/api/followup/book", json=body)
    print("manual book:", r.status_code, r.text[:300])
    assert r.status_code == 200
    d = r.json()
    assert d["date"] == body["date"] and d["start_time"] == "07:15" and d["type"] == "FOLLOW_UP"
    appt = DB.appointments.find_one({"id": d["id"]})
    assert appt and appt["doctor_id"] == SEED["did"]
    dup = s.post(f"{BASE_URL}/api/followup/book", json=body)
    assert dup.status_code == 409, dup.text


def test_12_followup_manual_past_and_missing(s):
    past = s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": SEED["pid"], "date": _day(-1), "start_time": "10:00", "fee_gnf": 0})
    assert past.status_code == 400
    miss = s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": SEED["pid"], "date": _day(3), "fee_gnf": 0})
    assert miss.status_code == 400
    bad = s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": SEED["pid"], "date": _day(3), "start_time": "99:99", "fee_gnf": 0})
    print("invalid time 99:99:", bad.status_code, bad.text[:150])
    today_past = s.post(f"{BASE_URL}/api/followup/book", json={"patient_id": SEED["pid"], "date": _day(0), "start_time": "00:01", "fee_gnf": 0})
    print("today 00:01:", today_past.status_code, today_past.text[:150])
    assert bad.status_code in (400, 422), "start_time 99:99 accepted"
    assert today_past.status_code == 400, "today with already-past time accepted"
