# Lot 2 espace médecin : documents (signature CR), allergies, créneaux, RDV staff, walk-in, secrétaire reçus.
import os
import re
import random
import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PWD = os.environ.get("SEED_USER_PASSWORD")
AISSATOU = "6afc652d5dcba12b580d19f4"


def _login(email):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PWD})
    if r.status_code != 200:
        pytest.skip(f"login {email} failed {r.status_code}")
    return s


@pytest.fixture(scope="module")
def doc():
    return _login("dr.diallo@keneya.gn")


@pytest.fixture(scope="module")
def sec():
    return _login("secretariat@keneya.gn")


@pytest.fixture(scope="module")
def created():
    return {"reports": [], "appts": [], "patients": []}


# Profil démo : ONMG fictif
def test_demo_onmg(doc):
    r = doc.get(f"{BASE_URL}/api/doctors/me")
    assert r.status_code == 200
    d = r.json()
    print("ONMG:", d.get("onmg_number") or d.get("order_number"), {k: v for k, v in d.items() if "onmg" in k.lower() or "ordre" in k.lower()})
    assert "DEMO-ONMG-0001" in str(d)


# Signature CR : draft -> validate -> send -> document ; state signé dans /documents
def test_report_sign_flow(doc, created):
    r = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": AISSATOU, "kind": "compte_rendu", "use_ai": False})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    created["reports"].append(rid)
    items = doc.get(f"{BASE_URL}/api/documents").json()["items"]
    row = next(i for i in items if i["id"] == rid)
    assert row["state"] == "draft" and row["type"] == "cr"
    nav = doc.get(f"{BASE_URL}/api/documents/nav").json()
    assert nav["todo"] >= 1
    v = doc.post(f"{BASE_URL}/api/reports/{rid}/validate")
    assert v.status_code == 200, v.text
    s = doc.post(f"{BASE_URL}/api/reports/{rid}/send")
    assert s.status_code == 200, s.text
    items = doc.get(f"{BASE_URL}/api/documents").json()["items"]
    row = next(i for i in items if i["id"] == rid)
    assert row["state"] == "signed"
    d = doc.get(f"{BASE_URL}/api/reports/{rid}/document")
    assert d.status_code == 200
    assert "DEMO-ONMG-0001" in d.text


def test_allergies_endpoint(doc, sec):
    r = doc.get(f"{BASE_URL}/api/documents/allergies", params={"ids": AISSATOU + ",6afc652e5dcba12b580d19f6"})
    assert r.status_code == 200 and isinstance(r.json(), dict)
    assert sec.get(f"{BASE_URL}/api/documents/allergies", params={"ids": AISSATOU}).status_code == 403


def test_secretary_documents_receipts_only(sec):
    r = sec.get(f"{BASE_URL}/api/documents")
    assert r.status_code == 200
    types = {i["type"] for i in r.json()["items"]}
    print("sec doc types:", types, len(r.json()["items"]))
    assert types <= {"rec"}


def test_today_demo_appts(doc):
    items = doc.get(f"{BASE_URL}/api/appointments/doctor").json()["items"]
    demo = [a for a in items if a["id"].startswith("DEMO_L2_")]
    assert len(demo) == 5
    assert sorted(a["status"] for a in demo) == ["ARRIVED", "ARRIVED", "COMPLETED", "CONFIRMED", "CONFIRMED"]


# Nouveau RDV : réservation d'un créneau libre puis annulation
def test_staff_book_and_cancel(doc, created):
    me = doc.get(f"{BASE_URL}/api/doctors/me").json()
    slots = doc.get(f"{BASE_URL}/api/slots", params={"doctor_id": me["id"]}).json()["items"]
    free = [s for s in slots if not s["is_booked"] and s["date"] > "2026-11-19"]
    assert free, "no free slot"
    s = free[0]
    r = doc.post(f"{BASE_URL}/api/appointments/staff-book", json={"patient_id": AISSATOU, "slot_id": s["id"], "mode": "IN_PERSON", "reason": "", "oral_consent": False})
    assert r.status_code == 200, r.text
    a = r.json()
    created["appts"].append(a["id"])
    assert a["date"] == s["date"] and a["start_time"] == s["start_time"]
    slots2 = doc.get(f"{BASE_URL}/api/slots", params={"doctor_id": me["id"]}).json()["items"]
    assert not any(x["id"] == s["id"] and not x["is_booked"] for x in slots2)
    c = doc.post(f"{BASE_URL}/api/appointments/{a['id']}/staff-cancel", json={"reason": "Autre", "detail": "TEST"})
    assert c.status_code == 200, c.text
    slots3 = doc.get(f"{BASE_URL}/api/slots", params={"doctor_id": me["id"]}).json()["items"]
    assert any(x["id"] == s["id"] and not x["is_booked"] for x in slots3), "slot not freed after staff-cancel"
    print("BOOKED_APPT", a["id"])


# Walk-in : recherche téléphone inconnu puis création
@pytest.mark.skipif(os.environ.get("RUN_WALKIN") != "1", reason="creates a patient; set RUN_WALKIN=1")
def test_walkin_lookup_and_new(doc, created):
    phone = f"+22462{random.randint(1000000, 9999999)}"
    r = doc.get(f"{BASE_URL}/api/patients/lookup", params={"phone": phone})
    assert r.status_code == 200 and not r.json().get("patient")
    r = doc.post(f"{BASE_URL}/api/walkin/new", json={"first_name": "TEST_Walk", "last_name": "Lot2", "birth_date": "1990-01-01",
                                                     "birth_date_approx": False, "phone": phone, "email": None, "sex": "F"})
    assert r.status_code == 200, r.text
    d = r.json()
    created["patients"].append(d["patient"]["id"])
    created["appts"].append(d["appointment"]["id"])
    assert d["appointment"]["status"] == "ARRIVED"
    r2 = doc.get(f"{BASE_URL}/api/patients/lookup", params={"phone": phone})
    assert r2.json().get("patient", {}).get("id") == d["patient"]["id"]
    print("CREATED", created)
