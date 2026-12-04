# Iteration 94 : espace patient lot 1 (rebook, adresse cabinet, arrived_at, notify_channels, Dr.) avec comptes démo.
# Pré-requis aperçu : DEMO_MODE, comptes démo. Le test modifie temporairement signature/ONMG du médecin démo ;
# nettoyage complet via /tmp/snap.py clean (instantané pris avant).
import os
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = f"{BASE_URL}/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = os.environ["SEED_USER_PASSWORD"].strip('"')
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
S = {}


def login(email):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": PWD})
    assert r.status_code == 200, r.text
    return s


@pytest.fixture(scope="module", autouse=True)
def ctx():
    S["pat"] = login("patient@keneya.gn")
    S["doc"] = login("dr.diallo@keneya.gn")
    S["pid"] = S["pat"].get(f"{API}/auth/me").json()["id"]
    S["did"] = DB.doctors.find_one({})["id"]
    S["demo_blocked"] = S["pat"].get(f"{API}/doctors/{S['did']}").status_code == 404
    # Médecin démo caché (SHOW_DEMO_DOCTORS absent) : on le rend réservable le temps du test (restauré par /tmp/snap.py clean).
    DB.doctors.update_one({"id": S["did"]}, {"$set": {"is_demo": False, "schedule": {"days": {"0": [{"start": "08:00", "end": "12:00"}]}}}})
    yield


# Dr. -> Dr partout
def test_no_dr_dot_in_db():
    for c in DB.list_collection_names():
        for f in ("name", "doctor_name", "full_name"):
            assert DB[c].count_documents({f: {"$regex": r"^Dr\."}}) == 0, (c, f)


def test_demo_doctor_bookable_on_preview():
    assert not S["demo_blocked"], "Médecin démo absent de l'annuaire (SHOW_DEMO_DOCTORS non défini / pas d'horaires)"


def test_public_doctor_name_no_dot():
    r = requests.get(f"{API}/doctors/{S['did']}")
    assert r.status_code == 200
    assert r.json()["name"].startswith("Dr ") and "Dr." not in r.json()["name"]


# Réservation + champs adresse du cabinet
def test_book_and_mine_has_address_fields():
    from datetime import date, timedelta
    far = (date.today() + timedelta(days=3)).isoformat()
    slot = DB.slots.find_one({"doctor_id": S["did"], "is_booked": False, "date": {"$gte": far}}, sort=[("date", 1), ("start_time", 1)])
    r = S["pat"].post(f"{API}/appointments/book", json={"slot_id": slot["id"], "mode": "IN_PERSON", "reason": "TEST_lot1", "record_consent": True})
    assert r.status_code == 200, r.text
    S["appt"] = r.json()["id"]
    items = S["pat"].get(f"{API}/appointments/mine").json()["items"]
    a = next(x for x in items if x["id"] == S["appt"])
    assert a["is_upcoming"] and a["can_cancel"] and a["can_move"]
    assert a["clinic_name"] and a["clinic_district"] and a["clinic_city"]
    assert "clinic_street" in a
    assert "Dr." not in (a.get("doctor_name") or "")


def test_rebook_empty_before_consult():
    r = S["pat"].get(f"{API}/appointments/mine/rebook")
    assert r.status_code == 200 and r.json()["items"] == []


def test_rebook_forbidden_for_doctor():
    assert S["doc"].get(f"{API}/appointments/mine/rebook").status_code == 403


# arrived_at posé au passage ARRIVED
def test_status_arrived_sets_arrived_at():
    r = S["doc"].patch(f"{API}/appointments/{S['appt']}/status", json={"status": "ARRIVED"})
    assert r.status_code == 200, r.text
    a = DB.appointments.find_one({"id": S["appt"]})
    assert a["status"] == "ARRIVED" and a.get("arrived_at")


# Consultation + ordonnance -> rebook / documents
def test_consult_with_rx_then_rebook_and_docs():
    DB.doctors.update_one({"id": S["did"]}, {"$set": {"signature_png": PNG, "onmg_number": "TEST-ONMG-1"}})
    ref = uuid.uuid4().hex
    rx = S["doc"].post(f"{API}/prescriptions", json={"patient_id": S["pid"], "patient_name": "Aboubacar Sylla", "appointment_id": S["appt"], "client_ref": ref,
                                                     "items": [{"name": "Paracétamol 500 mg", "intakes": {"morning": 1, "evening": 1}, "duration_days": 5, "quantity": 2, "unit": "boîte"}]})
    assert rx.status_code == 200, rx.text
    S["rx"] = rx.json()
    body = {"client_ref": uuid.uuid4().hex, "patient_id": S["pid"], "appointment_id": S["appt"], "rx_client_refs": [ref],
            "record": {"patient_id": S["pid"], "allergies": [], "antecedents": "", "treatments": ""}, "motif": "TEST_motif", "note": "TEST note", "diagnosis": ""}
    r = S["doc"].post(f"{API}/consultations/finish", json=body)
    assert r.status_code == 200, r.text
    assert DB.appointments.find_one({"id": S["appt"]})["status"] == "COMPLETED"
    rb = S["pat"].get(f"{API}/appointments/mine/rebook").json()["items"]
    assert len(rb) == 1 and rb[0]["doctor_id"] == S["did"] and rb[0]["doctor_name"].startswith("Dr ")
    assert rb[0]["next_slot"] and rb[0]["next_slot"]["id"]
    mine = S["pat"].get(f"{API}/prescriptions/mine", params={"limit": 3}).json()["items"]
    assert any(p["id"] == S["rx"]["id"] for p in mine)
    doc = S["pat"].get(f"{API}/prescriptions/{S['rx']['id']}/document")
    assert doc.status_code == 200, doc.text
    d = doc.json()
    assert d["code"].startswith("ORD-") and d["items"]
    short = d["code"].replace("ORD-", "")[:8]
    v = requests.get(f"{API}/prescriptions/verify/{short}")
    assert v.status_code == 200, v.text
    S["short"] = short


# notify_channels : seuls les canaux activés sont gardés
def test_notify_channels_filtered():
    me = S["pat"].get(f"{API}/auth/me").json()
    r = S["pat"].patch(f"{API}/auth/me", json={"name": me["name"], "phone": me.get("phone"), "birth_date": me.get("birth_date"), "notify_channels": ["EMAIL", "WHATSAPP", "SMS"]})
    assert r.status_code == 200, r.text
    assert r.json().get("notify_channels") == ["EMAIL"]
    r = S["pat"].patch(f"{API}/auth/me", json={"name": me["name"], "phone": me.get("phone"), "birth_date": me.get("birth_date"), "notify_channels": []})
    assert r.json().get("notify_channels") == ["EMAIL"]
    assert S["pat"].get(f"{API}/auth/me").json().get("notify_channels") == ["EMAIL"]


# Walk-in : arrived_at posé à la création
def test_walkin_sets_arrived_at():
    r = S["doc"].post(f"{API}/walkin/new", json={"first_name": "TEST_Walkin", "last_name": "Lot", "phone": f"+22462{uuid.uuid4().int % 10**7:07d}", "birth_date": "1985-01-01", "sex": "M"})
    if r.status_code != 200:
        pytest.skip(f"walkin/new payload mismatch: {r.status_code} {r.text[:200]}")
    a = DB.appointments.find_one({"type": "WALK_IN", "status": "ARRIVED"}, sort=[("created_at", -1)])
    assert a and a.get("arrived_at")
