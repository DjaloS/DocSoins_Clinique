"""Lot 4 suite 1 : familles de médicaments, catalogue avec family, encaissement partiel, motif d'allergie, consultation démo d'Aissatou."""
import asyncio
import os
import sys
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
from pymongo import MongoClient  # noqa: E402
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
PWD = os.environ.get("SEED_USER_PASSWORD")
AISSATOU = "6afc652d5dcba12b580d19f4"
STATE = {"invoices": [], "appt": None, "history": [], "notes": []}


@pytest.fixture(scope="module")
def doc():
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"email": "dr.diallo@keneya.gn", "password": PWD})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    return s


@pytest.fixture(scope="module")
def did(doc):
    r = doc.get(f"{BASE}/doctors/me")
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    run = lambda x: x
    for inv in STATE["invoices"]:
        i = run(db.invoices.find_one({"id": inv}))
        if i:
            field = {"CASH": "total_cash"}.get(i["method"], "total_cash")
            run(db.daily_cash_journals.update_one({"doctor_id": i["doctor_id"], "date": i["date"]}, {"$inc": {field: -i["amount_gnf"], "count": -1}}))
            run(db.invoices.delete_one({"id": inv}))
        run(db.receipts.delete_many({"invoice_id": inv}))
    aid = STATE.get("appt")
    if aid:
        a = run(db.appointments.find_one({"id": aid}))
        if a and a.get("slot_id"):
            run(db.slots.update_one({"id": a["slot_id"]}, {"$set": {"is_booked": False}}))
        run(db.appointments.delete_one({"id": aid}))
        run(db.notifications.delete_many({"appointment_id": aid}))
    for ref in STATE["notes"]:
        run(db.patient_records.update_one({"patient_id": AISSATOU}, {"$pull": {"clinical_notes": {"client_ref": ref}}}))
    for hid in STATE["history"]:
        run(db.record_history.delete_one({"id": hid}))


# Drug families endpoint
def test_families(doc):
    r = doc.get(f"{BASE}/drugs/families")
    assert r.status_code == 200
    items = r.json()["items"]
    keys = {f["key"] for f in items}
    assert {"penicillines", "ains", "macrolides"} <= keys
    pen = next(f for f in items if f["key"] == "penicillines")
    assert "amoxicilline" in pen["members"] and "penicilline" in pen["allergy_terms"]


# Catalog items carry family
def test_catalog_family(doc):
    r = doc.get(f"{BASE}/drugs/catalog")
    assert r.status_code == 200
    items = r.json()["items"] if isinstance(r.json(), dict) else r.json()
    assert items and all("family" in i for i in items[:50])
    amox = [i for i in items if "amoxicilline" in (i.get("dci") or "").lower() and "clavul" not in (i.get("dci") or "").lower()]
    assert amox, "no amoxicilline"
    assert all(i["family"] == "penicillines" for i in amox), {i["dci"]: i["family"] for i in amox if i["family"] != "penicillines"}
    para = [i for i in items if (i.get("dci") or "").lower() == "paracétamol"]
    assert para and all(i["family"] is None for i in para)


# Allergy override note recorded in the file
def test_allergy_override(doc):
    r = doc.post(f"{BASE}/records/allergy-override", json={"patient_id": AISSATOU, "drug": "TEST_Amoxicilline 500 mg", "allergy": "Pénicilline",
                                                          "family": "pénicillines", "reason": "TEST_iter113 motif"})
    assert r.status_code == 200, r.text
    assert r.json().get("ok") is True
    rec = db.patient_records.find_one({"patient_id": AISSATOU}, {"clinical_notes.client_ref": 1, "clinical_notes.date": 1})
    last = rec["clinical_notes"][-1]
    assert last["client_ref"].startswith("ovr-")
    STATE["notes"].append(last["client_ref"])
    h = db.record_history.find_one({"patient_id": AISSATOU, "fields": "allergy_override"}, sort=[("at", -1)])
    assert h
    STATE["history"].append(h["id"])


def test_allergy_override_empty_reason(doc):
    r = doc.post(f"{BASE}/records/allergy-override", json={"patient_id": AISSATOU, "drug": "TEST_x", "allergy": "Pénicilline", "reason": ""})
    print("empty reason", r.status_code, r.text[:200])
    if r.status_code == 200:
        rec = db.patient_records.find_one({"patient_id": AISSATOU}, {"clinical_notes.client_ref": 1})
        STATE["notes"].append(rec["clinical_notes"][-1]["client_ref"])
        h = db.record_history.find_one({"patient_id": AISSATOU, "fields": "allergy_override"}, sort=[("at", -1)])
        STATE["history"].append(h["id"])
    assert r.status_code in (400, 422), "empty reason accepted by backend"


def _book(doc, did):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    slots = [s for s in doc.get(f"{BASE}/slots", params={"doctor_id": did}).json()["items"]
             if not s["is_booked"] and s["date"] > now[:10]]
    assert slots, "no free future slot"
    r = doc.post(f"{BASE}/appointments/staff-book", json={"slot_id": slots[-1]["id"], "patient_id": AISSATOU, "reason": "TEST_iter113", "oral_consent": True})
    assert r.status_code == 200, r.text
    STATE["appt"] = r.json()["id"]
    return r.json()["id"]


# Partial cash payment -> appointment PARTIAL
def test_cash_partial(doc, did):
    aid = _book(doc, did)
    r = doc.post(f"{BASE}/billing/cash", json={"doctor_id": did, "amount_gnf": 30000, "amount_received_gnf": 10000, "patient_name": "Aissatou Bah",
                                                "patient_id": AISSATOU, "appointment_id": aid, "partial": True, "client_ref": f"TEST_iter113_{os.urandom(4).hex()}"})
    assert r.status_code == 200, r.text
    inv = r.json()
    STATE["invoices"].append(inv["id"])
    assert inv["partial"] is True and inv["amount_gnf"] == 10000 and inv["due_gnf"] == 30000 and inv["change_gnf"] == 0
    a = db.appointments.find_one({"id": aid}, {"_id": 0})
    assert a["payment_status"] == "PARTIAL" and a.get("paid_gnf") == 10000
    rc = db.receipts.find_one({"invoice_id": inv["id"]})
    assert rc and rc["due_gnf"] == 30000


def test_cash_partial_invalid(doc, did):
    for recv in (0, 30000, 40000):
        r = doc.post(f"{BASE}/billing/cash", json={"doctor_id": did, "amount_gnf": 30000, "amount_received_gnf": recv, "patient_name": "TEST_x",
                                                    "partial": True})
        assert r.status_code == 400, (recv, r.text)


def test_cash_insufficient_full(doc, did):
    r = doc.post(f"{BASE}/billing/cash", json={"doctor_id": did, "amount_gnf": 30000, "amount_received_gnf": 10000, "patient_name": "TEST_x"})
    assert r.status_code == 400


# Demo consultation for Aissatou
def test_demo_consult():
    c = db.consultations.find_one({"patient_id": AISSATOU, "is_demo_data": True, "status": "DONE"}, {"_id": 0, "enc_vitals": 0})
    assert c, "no demo consultation"
    assert c["started_at"] < c["finished_at"]
    print("start", c["started_at"], "end", c["finished_at"])
    assert c["prescriptions"] and c["rx_client_refs"]
    rx = db.prescriptions.find_one({"client_ref": c["rx_client_refs"][0]})
    assert rx
    inv = db.invoices.find_one({"appointment_id": c["appointment_id"], "status": "SUCCESSFUL"})
    assert inv and inv["amount_gnf"] == 30000
    rep = db.medical_reports.find_one({"patient_id": AISSATOU, "is_demo_data": True})
    assert rep
