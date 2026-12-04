# Iteration 70 – grouped corrections: report titles frozen on PUT, cash journal close with counted cash/gap,
# cashier payment on an appointment, /forfaits route, unread messages for the mobile badge. Run with -n 0.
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
TODAY = datetime.now(timezone.utc).date().isoformat()
ST = {"reports": [], "appts": [], "invoices": [], "msgs": [], "journal_created": False, "share": False,
      "t0": datetime.now(timezone.utc).isoformat()}
TEMPLATE = ["Motif", "Anamnèse", "Examen clinique", "Diagnostic retenu", "Conduite à tenir", "Traitement", "Prochain rendez-vous"]


def sess(role):
    u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


@pytest.fixture(scope="module", autouse=True)
def setup_cleanup():
    ST["journal_created"] = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY}) is None
    if not DB.record_shares.find_one({"patient_id": PID, "doctor_id": DID, "active": True}):
        DB.record_shares.insert_one({"patient_id": PID, "doctor_id": DID, "active": True, "basis": "share", "is_test": True,
                                     "created_at": datetime.now(timezone.utc).isoformat()})
        ST["share"] = True
    yield
    DB.medical_reports.delete_many({"id": {"$in": ST["reports"]}})
    DB.appointments.delete_many({"id": {"$in": ST["appts"]}})
    DB.invoices.delete_many({"id": {"$in": ST["invoices"]}})
    DB.receipts.delete_many({"invoice_id": {"$in": ST["invoices"]}})
    DB.messages.delete_many({"id": {"$in": ST["msgs"]}})
    DB.notifications.delete_many({"kind": "message", "created_at": {"$gte": ST["t0"]}, "conv_id": "cabinet",
                                  "user_id": ACC["doctor"]["uid"]})
    if ST["journal_created"]:
        DB.daily_cash_journals.delete_many({"doctor_id": DID, "date": TODAY})
    if ST["share"]:
        DB.record_shares.delete_many({"patient_id": PID, "doctor_id": DID, "is_test": True})


# Report: PUT with modified titles keeps template titles, content saved
def test_01_report_titles_frozen():
    doc = sess("doctor")
    r = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "TEST70 motif",
                                                         "consult_ref": f"TEST70-{uuid.uuid4().hex[:8]}"})
    assert r.status_code == 200, r.text
    rep = r.json()
    ST["reports"].append(rep["id"])
    titles = [s["title"] for s in rep["sections"]]
    assert titles == TEMPLATE, titles
    body = {"sections": [{"title": f"HACK {i} typed text", "content": f"TEST70 content {i}"} for i in range(len(titles))]}
    u = doc.put(f"{BASE_URL}/api/reports/{rep['id']}", json=body)
    assert u.status_code == 200, u.text
    assert [s["title"] for s in u.json()["sections"]] == TEMPLATE
    g = doc.get(f"{BASE_URL}/api/reports/patient/{PID}")
    assert g.status_code == 200
    secs = next(x for x in g.json()["items"] if x["id"] == rep["id"])["sections"]
    assert [s["title"] for s in secs] == TEMPLATE
    assert secs[2]["content"] == "TEST70 content 2"


# No stored report has a section title outside its template list (damaged reports repaired)
def test_02_no_damaged_reports_for_test_doctor():
    doc = sess("doctor")
    r = doc.get(f"{BASE_URL}/api/reports/patient/{PID}")
    assert r.status_code == 200
    for it in r.json()["items"]:
        if it["kind"] == "compte_rendu" and it.get("mine"):
            assert all(s["title"] in TEMPLATE for s in it["sections"]), it["sections"]


# Cashier: pay a today appointment, then close journal with counted cash -> gap stored
def test_03_pay_and_close_with_gap():
    if not ST["journal_created"]:
        pytest.skip("journal already exists today for TEST-doctor, not touching it")
    aid = f"TEST_70-{uuid.uuid4()}"
    DB.appointments.insert_one({"id": aid, "doctor_id": DID, "patient_id": PID, "patient_name": "test patient caisse",
                                "date": TODAY, "start_time": "23:40", "end_time": "23:50", "status": "CONFIRMED", "fee_gnf": 150000,
                                "payment_status": "PENDING", "created_at": datetime.now(timezone.utc).isoformat()})
    ST["appts"].append(aid)
    sec = sess("secretary")
    p = sec.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": 150000, "amount_received_gnf": 200000,
                                                        "patient_name": "test patient caisse", "patient_id": PID, "appointment_id": aid,
                                                        "method": "CASH", "client_ref": str(uuid.uuid4())})
    assert p.status_code == 200, p.text
    ST["invoices"].append(p.json()["id"])
    assert p.json()["change_gnf"] == 50000
    assert DB.appointments.find_one({"id": aid})["payment_status"] == "PAID"
    j = sec.get(f"{BASE_URL}/api/billing/journal", params={"doctor_id": DID, "date": TODAY}).json()
    assert j["total_cash"] >= 150000 and j["status"] == "OPEN"
    counted = j["total_cash"] - 5000
    c = sec.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": DID, "date": TODAY, "counted_cash_gnf": counted})
    assert c.status_code == 200, c.text
    d = c.json()
    assert d["status"] == "CLOSED" and d["counted_cash_gnf"] == counted and d["cash_gap_gnf"] == -5000
    assert d["bordereau_number"].startswith("BORD-")
    stored = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY})
    assert stored["counted_cash_gnf"] == counted and stored["cash_gap_gnf"] == -5000
    again = sec.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": DID, "date": TODAY})
    assert again.status_code == 400


# Close validation: negative counted cash rejected
def test_04_close_negative_rejected():
    sec = sess("secretary")
    r = sec.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": DID, "date": "2001-01-01", "counted_cash_gnf": -1})
    assert r.status_code == 422


# Secretary -> cabinet message gives doctor an unread count (mobile Plus badge source)
def test_05_unread_for_doctor():
    sec, doc = sess("secretary"), sess("doctor")
    m = sec.post(f"{BASE_URL}/api/messages", json={"conv_id": "cabinet", "text": "TEST_70 badge"})
    assert m.status_code == 200, m.text
    ST["msgs"].append(m.json()["id"])
    u = doc.get(f"{BASE_URL}/api/messages/unread").json()
    assert u["enabled"] is True and u["count"] >= 1
    doc.get(f"{BASE_URL}/api/messages/cabinet")
    assert doc.get(f"{BASE_URL}/api/messages/unread").json()["count"] == 0


# /forfaits SPA route served (redirect handled client side)
def test_06_forfaits_route_served():
    r = requests.get(f"{BASE_URL}/forfaits", allow_redirects=True)
    assert r.status_code == 200
