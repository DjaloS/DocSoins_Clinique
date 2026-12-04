# Iteration 71 – closed cash register never reopens (late payment -> next day's journal with note),
# report templates: only catalog titles accepted (PUT /api/reports/templates/{kind}), DB scan of templates. Run with -n 0.
import os
import sys
import uuid
from datetime import datetime, timezone, timedelta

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
TOMORROW = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
ST = {"appts": [], "invoices": [], "new_today": False, "new_tomorrow": False, "tpl": None}


def sess(role):
    u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


def mk_appt(fee):
    aid = f"TEST_71-{uuid.uuid4()}"
    DB.appointments.insert_one({"id": aid, "doctor_id": DID, "patient_id": PID, "patient_name": "test patient 71", "date": TODAY,
                                "start_time": "23:40", "end_time": "23:50", "status": "CONFIRMED", "fee_gnf": fee,
                                "payment_status": "PENDING", "created_at": datetime.now(timezone.utc).isoformat()})
    ST["appts"].append(aid)
    return aid


def pay(sec, aid, amount, received):
    p = sec.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": amount, "amount_received_gnf": received,
                                                        "patient_name": "test patient 71", "patient_id": PID, "appointment_id": aid,
                                                        "method": "CASH", "client_ref": str(uuid.uuid4())})
    assert p.status_code == 200, p.text
    ST["invoices"].append(p.json()["id"])
    return p.json()


@pytest.fixture(scope="module", autouse=True)
def setup_cleanup():
    ST["new_today"] = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY}) is None
    ST["new_tomorrow"] = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TOMORROW}) is None
    d = DB.doctors.find_one({"id": DID}, {"report_templates": 1})
    ST["tpl"] = (d or {}).get("report_templates")
    yield
    DB.appointments.delete_many({"id": {"$in": ST["appts"]}})
    DB.invoices.delete_many({"id": {"$in": ST["invoices"]}})
    DB.receipts.delete_many({"invoice_id": {"$in": ST["invoices"]}})
    if ST["new_today"]:
        DB.daily_cash_journals.delete_many({"doctor_id": DID, "date": TODAY})
    if ST["new_tomorrow"]:
        DB.daily_cash_journals.delete_many({"doctor_id": DID, "date": TOMORROW})
    if ST["tpl"] is None:
        DB.doctors.update_one({"id": DID}, {"$unset": {"report_templates": ""}})
    else:
        DB.doctors.update_one({"id": DID}, {"$set": {"report_templates": ST["tpl"]}})


# Closure: payment after closure goes into tomorrow's journal; closed journal untouched
def test_01_late_payment_goes_to_next_day():
    if not (ST["new_today"] and ST["new_tomorrow"]):
        pytest.skip("journals already exist for TEST-doctor today/tomorrow, not touching them")
    sec = sess("secretary")
    pay(sec, mk_appt(100000), 100000, 100000)
    c = sec.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": DID, "date": TODAY, "counted_cash_gnf": 95000})
    assert c.status_code == 200, c.text
    before = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY}, {"_id": 0})
    assert before["status"] == "CLOSED" and before["cash_gap_gnf"] == -5000
    aid2 = mk_appt(120000)
    inv = pay(sec, aid2, 120000, 150000)
    exp_note = f"Paiement du {TODAY[8:10]}/{TODAY[5:7]} reçu après clôture"
    assert inv["date"] == TOMORROW, inv
    stored = DB.invoices.find_one({"id": inv["id"]})
    assert stored["date"] == TOMORROW and stored["original_date"] == TODAY and stored["late_note"] == exp_note
    after = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY}, {"_id": 0})
    for k in ("status", "total_cash", "count", "counted_cash_gnf", "cash_gap_gnf", "bordereau_number", "closed_at"):
        assert after.get(k) == before.get(k), k
    tj = sec.get(f"{BASE_URL}/api/billing/journal", params={"doctor_id": DID, "date": TOMORROW}).json()
    assert tj["status"] == "OPEN" and tj["total_cash"] == 120000 and tj["count"] == 1
    tjd = sec.get(f"{BASE_URL}/api/billing/journal", params={"doctor_id": DID, "date": TODAY}).json()
    assert tjd["status"] == "CLOSED" and tjd["total_cash"] == 100000
    assert DB.appointments.find_one({"id": aid2})["payment_status"] == "PAID"
    # re-close today still refused
    assert sec.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": DID, "date": TODAY}).status_code == 400
    # tomorrow's invoices list contains the late invoice with note
    items = sec.get(f"{BASE_URL}/api/billing/invoices", params={"doctor_id": DID, "date": TOMORROW}).json()["items"]
    li = next(i for i in items if i["id"] == inv["id"])
    assert li.get("late_note") == exp_note


# Templates: unknown titles filtered out, all unknown -> 400, catalog exposed
def test_02_template_rejects_unknown_titles():
    doc = sess("doctor")
    g = doc.get(f"{BASE_URL}/api/reports/templates")
    assert g.status_code == 200
    items = g.json()["items"]
    assert all(isinstance(i.get("catalog"), list) and i["catalog"] for i in items)
    r = doc.put(f"{BASE_URL}/api/reports/templates/compte_rendu", json={"sections": ["Patient atteint du paludisme", "Motif"], "instructions": ""})
    assert r.status_code == 200, r.text
    cr = next(i for i in r.json()["items"] if i["kind"] == "compte_rendu")
    assert cr["sections"] == ["Motif"] and cr["custom"] is True
    stored = DB.doctors.find_one({"id": DID})["report_templates"]["compte_rendu"]["sections"]
    assert stored == ["Motif"]
    bad = doc.put(f"{BASE_URL}/api/reports/templates/compte_rendu", json={"sections": ["Texte libre 1", "Autre texte"]})
    assert bad.status_code == 400, bad.text
    assert doc.put(f"{BASE_URL}/api/reports/templates/inconnu", json={"sections": ["Motif"]}).status_code == 404
    d = doc.delete(f"{BASE_URL}/api/reports/templates/compte_rendu")
    assert d.status_code == 200
    assert next(i for i in d.json()["items"] if i["kind"] == "compte_rendu")["custom"] is False


# DB scan: no doctor template contains a title outside its catalog
def test_03_no_doctor_template_with_unknown_titles():
    from routers.reports import _catalog
    bad = []
    for d in DB.doctors.find({"report_templates": {"$exists": True, "$ne": {}}}, {"id": 1, "specialty": 1, "report_templates": 1}):
        for kind, tpl in (d.get("report_templates") or {}).items():
            cat = _catalog(kind, d.get("specialty"))
            unk = [s for s in (tpl or {}).get("sections", []) if s not in cat]
            if unk:
                bad.append((d["id"], kind, unk))
    assert not bad, bad


# Bordereau active methods endpoint used by the PDF
def test_04_active_methods():
    sec = sess("secretary")
    r = sec.get(f"{BASE_URL}/api/doctors/payment-methods/active")
    assert r.status_code == 200
    assert "CASH" in r.json()["active"]
    print("active methods", r.json()["active"])
