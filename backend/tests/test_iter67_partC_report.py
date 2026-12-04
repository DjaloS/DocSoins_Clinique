# Iteration 67 – Part C retest: /reports/draft idempotent per consult_ref, prefill rx -> 'Traitement' (not 'Conduite à tenir'),
# PUT persistence of Traitement, concurrent POST race. Uses permanent TEST- accounts. Run with -n 0. Cleans only created data.
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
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
ST = {"rx": [], "reports": [], "share": False}
TODO = "[À compléter]"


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
    DB.prescriptions.delete_many({"client_ref": {"$in": ST["rx"]}})
    DB.medical_reports.delete_many({"id": {"$in": ST["reports"]}})
    if ST["share"]:
        DB.record_shares.delete_many({"patient_id": PID, "doctor_id": DID, "is_test": True})


@pytest.fixture(scope="module")
def doc():
    return sess("doctor")


def draft(s, **kw):
    body = {"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "TEST67 motif", **kw}
    r = s.post(f"{BASE_URL}/api/reports/draft", json=body)
    assert r.status_code == 200, r.text
    ST["reports"].append(r.json()["id"])
    return r.json()


def sec(secs, start):
    return next(s for s in secs if s["title"].lower().startswith(start))


# Prefill: signed rx goes into Traitement; Conduite à tenir stays TODO (no duplication)
def test_01_rx_in_traitement_not_conduite(doc):
    cref = uuid.uuid4().hex
    ST["rx"].append(cref)
    rx = doc.post(f"{BASE_URL}/api/prescriptions", json={"patient_id": PID, "patient_name": TA.ACCOUNTS["patient"][1], "items": [ITEM], "client_ref": cref})
    assert rx.status_code == 200, rx.text
    d = draft(doc, note="TEST67 histoire", rx_client_refs=[cref], consult_ref=uuid.uuid4().hex)
    secs = d["sections"]
    assert "TEST_Amoxicilline" in sec(secs, "traitement")["content"], secs
    assert sec(secs, "conduite")["content"] == TODO, secs
    assert sum("TEST_Amoxicilline" in s["content"] for s in secs) == 1


# Prefill: treatment text fallback lands in Traitement only
def test_02_treatment_text(doc):
    d = draft(doc, treatment="TEST67 Paracetamol 1g", consult_ref=uuid.uuid4().hex)
    assert "TEST67 Paracetamol" in sec(d["sections"], "traitement")["content"]
    assert sec(d["sections"], "conduite")["content"] == TODO


# Idempotence: second POST with same consult_ref returns same id, 1 doc in DB, content unchanged
def test_03_same_consult_ref_returns_existing(doc):
    c = uuid.uuid4().hex
    a = draft(doc, consult_ref=c)
    b = draft(doc, consult_ref=c, motif="TEST67 other")
    assert a["id"] == b["id"]
    assert DB.medical_reports.count_documents({"consult_ref": c}) == 1
    assert sec(b["sections"], "motif")["content"] == "TEST67 motif"


# Without consult_ref: each POST creates a new doc (no false dedupe)
def test_04_no_consult_ref_creates_new(doc):
    a = draft(doc)
    b = draft(doc)
    assert a["id"] != b["id"]


# Other doctor with same consult_ref is not given doctor1's report
def test_05_other_doctor_same_ref():
    c = uuid.uuid4().hex
    a = draft(sess("doctor"), consult_ref=c)
    r = sess("doctor2").post(f"{BASE_URL}/api/reports/draft", json={"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "consult_ref": c})
    if r.status_code == 200:
        ST["reports"].append(r.json()["id"])
        assert r.json()["id"] != a["id"]
    else:
        assert r.status_code in (403, 404)


# PUT persists Traitement, GET by patient returns it
def test_06_put_persists(doc):
    c = uuid.uuid4().hex
    d = draft(doc, consult_ref=c)
    secs = [{**s, "content": "TEST67 Amox 1-0-1" if s["title"] == "Traitement" else s["content"]} for s in d["sections"]]
    r = doc.put(f"{BASE_URL}/api/reports/{d['id']}", json={"sections": secs})
    assert r.status_code == 200
    items = doc.get(f"{BASE_URL}/api/reports/patient/{PID}").json()["items"]
    g = next(x for x in items if x["id"] == d["id"])
    assert sec(g["sections"], "traitement")["content"] == "TEST67 Amox 1-0-1"
    # re-POST same consult_ref returns the edited version
    again = draft(doc, consult_ref=c)
    assert sec(again["sections"], "traitement")["content"] == "TEST67 Amox 1-0-1"


# Race: 5 concurrent POSTs with same consult_ref -> must be exactly 1 doc
def test_07_concurrent_same_ref():
    c = uuid.uuid4().hex
    ss = [sess("doctor") for _ in range(5)]
    body = {"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "TEST67 race", "consult_ref": c}
    with ThreadPoolExecutor(5) as ex:
        rs = list(ex.map(lambda s: s.post(f"{BASE_URL}/api/reports/draft", json=body), ss))
    for r in rs:
        if r.status_code == 200:
            ST["reports"].append(r.json()["id"])
    n = DB.medical_reports.count_documents({"consult_ref": c})
    print("concurrent statuses", [r.status_code for r in rs], "docs", n)
    assert n == 1, f"{n} reports for one consult_ref under concurrent POST"
