# Iteration 60 – Retouche b (sex) + PART 3 prescription lifecycle (create/sign guards, correct, cancel, renew, verify, share)
import json
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
SEED = json.load(open("/tmp/iter57_ui.json"))
TOKEN = open("/tmp/tok.txt").read().strip()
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


# Retouche b – sex
def test_patch_sex_and_bad_value(s):
    r = s.patch(f"{BASE_URL}/api/patients/{SEED['pid']}/sex", json={"sex": "F"})
    assert r.status_code == 200 and r.json()["sex"] == "F"
    assert s.patch(f"{BASE_URL}/api/patients/{SEED['pid']}/sex", json={"sex": "X"}).status_code == 422
    rec = s.get(f"{BASE_URL}/api/records/{SEED['pid']}").json()
    print("record sex field:", rec.get("sex"), rec.get("patient_sex"))


def test_create_patient_with_sex(s):
    tag = uuid.uuid4().hex[:6]
    r = s.post(f"{BASE_URL}/api/patients", json={"first_name": "TEST_Aissatou", "last_name": f"SEX{tag}", "birth_date": "1990-01-01",
                                                 "phone": f"62{uuid.uuid4().int % 10**7:07d}", "sex": "M"})
    print(r.status_code, r.text[:200])
    assert r.status_code == 200
    assert r.json().get("sex") == "M"
    open("/tmp/iter60_created_patient.txt", "a").write(r.json()["id"] + "\n")
    bad = s.post(f"{BASE_URL}/api/patients", json={"first_name": "TEST_A", "last_name": "B", "birth_date": "1990-01-01", "phone": "620000001", "sex": "Z"})
    assert bad.status_code == 422


# Step 5 – signature required (doctor has ONMG but NO signature)
def test_rx_blocked_without_signature(s):
    r = rx(s)
    print("no-signature create:", r.status_code, r.text[:200])
    if r.status_code == 200:
        s.post(f"{BASE_URL}/api/prescriptions/{r.json()['id']}/cancel")
    assert r.status_code in (400, 409), "Prescription created although doctor has no signature"


def test_signature_upload(s):
    png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
    r = s.put(f"{BASE_URL}/api/doctors/me/signature", json={"data_url": png})
    print("signature (PUT needs step-up MFA):", r.status_code, r.text[:200])
    # PUT requires step-up MFA -> seed signature directly for test
    from pymongo import MongoClient
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]].doctors.update_one({"id": SEED["did"]}, {"$set": {"signature_png": png}})
    assert s.get(f"{BASE_URL}/api/doctors/me/signature").json()["data_url"] == png


# Steps 8/9 – correct, cancel with reason, renew, verify
def test_lifecycle(s):
    a = rx(s); assert a.status_code == 200, a.text
    a = a.json(); assert a["status"] == "ISSUED" and a["version"] == 1
    v = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").json()
    assert v["valid"] is True
    short = a["code"].replace("ORD-", "")[:8]
    assert requests.get(f"{BASE_URL}/api/prescriptions/verify/{short}").json()["code"] == a["code"]
    b = rx(s, replaces_id=a["id"]); assert b.status_code == 200, b.text
    b = b.json(); assert b["version"] == 2 and b["replaces_id"] == a["id"]
    va = requests.get(f"{BASE_URL}/api/prescriptions/verify/{a['code']}").json()
    print("verify replaced:", va)
    assert va["valid"] is False and va["status"] == "CANCELLED"
    rep_flag = "superseded_by" in va or va.get("status") == "REPLACED" or "replaced" in json.dumps(va).lower()
    c = s.post(f"{BASE_URL}/api/prescriptions/{b['id']}/cancel", json={"reason": "TEST_erreur de dosage"})
    assert c.status_code == 200
    hist = s.get(f"{BASE_URL}/api/prescriptions/patient/{SEED['pid']}").json()["items"]
    hb = next(h for h in hist if h["id"] == b["id"])
    print("cancelled item keys:", sorted(hb.keys()))
    reason_kept = any("reason" in k for k in hb.keys())
    # Renew = copy as new prescription
    r = rx(s); assert r.status_code == 200
    assert rep_flag, "verify endpoint does not distinguish 'replaced' from 'cancelled'"
    assert reason_kept, "cancel reason not stored/returned"


def test_share_channels(s):
    a = rx(s).json()
    e = s.post(f"{BASE_URL}/api/prescriptions/{a['id']}/share", json={"channel": "EMAIL"})
    print("share EMAIL:", e.status_code, e.text[:200])
    assert e.status_code == 200, "EMAIL channel not accepted by /share"


def test_document_pdf_payload(s):
    a = rx(s).json()
    d = s.get(f"{BASE_URL}/api/prescriptions/{a['id']}/document").json()
    assert d["code"] == a["code"]
    assert d["doctor"]["onmg_number"] == "TEST-ONMG-57"
    assert d["doctor"].get("signature", "").startswith("data:image/png")


def test_onmg_required(s):
    os.system("cd /app/backend && python tests/iter57_ui_seed.py onmg '' >/dev/null")
    try:
        r = rx(s)
        print("no-onmg:", r.status_code, r.text[:200])
        assert r.status_code == 409
    finally:
        os.system("cd /app/backend && python tests/iter57_ui_seed.py onmg TEST-ONMG-57 >/dev/null")
