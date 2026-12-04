# Lot 3 espace médecin : créneaux libres (RDV sans créneau, passés), double réservation, annulation PATCH, identité, consultations, historique dossier.
import os
import asyncio
import uuid
from datetime import datetime, timezone
import pytest
import requests
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PWD = os.environ.get("SEED_USER_PASSWORD")
AISSATOU = "6afc652d5dcba12b580d19f4"
MAMADOU = "6afc652e5dcba12b580d19f6"
TODAY = datetime.now(timezone.utc).date().isoformat()


def _db():
    return AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def run(coro_fn):
    async def w():
        return await coro_fn(_db())
    return asyncio.new_event_loop().run_until_complete(w())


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
def doctor_id(doc):
    return doc.get(f"{BASE_URL}/api/doctors/me").json()["id"]


@pytest.fixture(scope="module")
def created():
    c = {"slots": [], "appts": [], "history": [], "notif_times": [], "start": datetime.now(timezone.utc).isoformat()}
    yield c
    async def clean(db):
        if c["slots"]:
            await db.slots.delete_many({"id": {"$in": c["slots"]}})
        if c["appts"]:
            await db.appointments.delete_many({"id": {"$in": c["appts"]}})
        if c["history"]:
            await db.record_history.delete_many({"id": {"$in": c["history"]}})
        for t in c.get("notif_times", []):
            await db.notifications.delete_many({"user_id": AISSATOU, "kind": "appointment", "created_at": {"$gte": c["start"]}, "body": {"$regex": f"à {t} "}})
    run(clean)


def _free(doc, doctor_id):
    r = doc.get(f"{BASE_URL}/api/slots", params={"doctor_id": doctor_id, "date": TODAY})
    assert r.status_code == 200
    return r.json()["items"]


# Créneaux libres : 09:00 / 09:30 (DEMO_L2) exclus, et heures passées exclues
def test_free_slots_exclude_taken_and_past(doc, doctor_id):
    items = _free(doc, doctor_id)
    times = [s["start_time"] for s in items]
    now = datetime.now(timezone.utc).strftime("%H:%M")
    print("free today:", times, "now", now)
    assert "09:00" not in times and "09:30" not in times
    assert all(t > now for t in times)


# Créneau non réservé mais heure occupée par un RDV actif sans créneau lié (16:00 DEMO Ibrahima Keita) -> exclu + staff-book 400
def test_unlinked_taken_time_excluded_and_book_rejected(doc, doctor_id, created):
    sid = f"TEST_{uuid.uuid4()}"
    past_id = f"TEST_{uuid.uuid4()}"
    async def ins(db):
        await db.slots.insert_one({"id": sid, "doctor_id": doctor_id, "date": TODAY, "start_time": "16:00", "end_time": "16:30", "is_booked": False})
        await db.slots.insert_one({"id": past_id, "doctor_id": doctor_id, "date": TODAY, "start_time": "00:00", "end_time": "00:30", "is_booked": False})
    run(ins)
    created["slots"] += [sid, past_id]
    ids = [s["id"] for s in _free(doc, doctor_id)]
    assert sid not in ids, "16:00 taken by an active unlinked appointment must not be free"
    assert past_id not in ids, "past slot today must not be listed"
    r = doc.post(f"{BASE_URL}/api/appointments/staff-book", json={"slot_id": sid, "patient_id": AISSATOU, "reason": "TEST_double"})
    print("double book:", r.status_code, r.text[:200])
    assert r.status_code == 400


# staff-book puis PATCH status CANCELLED libère le créneau ; re-réservation du même créneau refusée tant qu'actif
def test_patch_cancel_frees_slot(doc, doctor_id, created):
    items = _free(doc, doctor_id)
    if not items:
        pytest.skip("no free slot today")
    slot = items[-1]
    r = doc.post(f"{BASE_URL}/api/appointments/staff-book", json={"slot_id": slot["id"], "patient_id": AISSATOU, "reason": "TEST_lot3"})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    created["appts"].append(aid)
    created["notif_times"].append(slot["start_time"])
    assert slot["id"] not in [s["id"] for s in _free(doc, doctor_id)]
    r2 = doc.post(f"{BASE_URL}/api/appointments/staff-book", json={"slot_id": slot["id"], "patient_id": MAMADOU, "reason": "TEST_lot3b"})
    assert r2.status_code == 400
    p = doc.patch(f"{BASE_URL}/api/appointments/{aid}/status", json={"status": "CANCELLED"})
    assert p.status_code == 200 and p.json()["status"] == "CANCELLED"
    s = run(lambda db: db.slots.find_one({"id": slot["id"]}, {"_id": 0}))
    assert s["is_booked"] is False
    a = run(lambda db: db.appointments.find_one({"id": aid}, {"_id": 0}))
    assert a["status"] == "CANCELLED"
    assert slot["id"] in [x["id"] for x in _free(doc, doctor_id)]


# Identité : médecin et secrétaire, aucune donnée médicale
@pytest.mark.parametrize("who", ["doc", "sec"])
def test_identity_no_medical(who, request):
    s = request.getfixturevalue(who)
    r = s.get(f"{BASE_URL}/api/patients/{AISSATOU}/identity")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["name"] == "Aissatou Bah"
    assert "phone_masked" in d and "622123456" not in str(d)
    for k in ("allergies", "antecedents", "treatments", "blood_type", "clinical_notes"):
        assert k not in d
    assert isinstance(d["invoices"], list)


def test_identity_invalid_404(doc):
    assert doc.get(f"{BASE_URL}/api/patients/notanid/identity").status_code == 404


# Consultations terminées du patient : motif / diagnostic / documents
def test_consultations_patient(doc, sec):
    r = doc.get(f"{BASE_URL}/api/consultations/patient/{AISSATOU}")
    assert r.status_code == 200
    items = r.json()["items"]
    print(items)
    assert len(items) >= 1
    c = next((i for i in items if i.get("client_ref") == "demo-l3-aissatou-1"), items[0])
    assert c["motif"] and isinstance(c["documents"], list)
    assert "diagnosis" in c
    assert sec.get(f"{BASE_URL}/api/consultations/patient/{AISSATOU}").status_code == 403


# PUT /api/records : historique (fields + valeurs chiffrées), puis retour à la valeur initiale
def test_record_history(doc, created):
    rec = doc.get(f"{BASE_URL}/api/records/{AISSATOU}").json()
    assert "Pénicilline" in rec["allergies"]
    orig = rec["antecedents"]
    base = {k: rec.get(k) for k in ("allergies", "no_known_allergy", "antecedents", "treatments", "blood_type", "pregnant", "due_date", "breastfeeding")}
    base["patient_id"] = AISSATOU
    before = run(lambda db: db.record_history.count_documents({"patient_id": AISSATOU}))
    r = doc.put(f"{BASE_URL}/api/records", json={**base, "antecedents": "TEST_antecedent"})
    assert r.status_code == 200, r.text
    assert r.json()["antecedents"] == "TEST_antecedent"
    assert doc.get(f"{BASE_URL}/api/records/{AISSATOU}").json()["antecedents"] == "TEST_antecedent"
    rows = run(lambda db: db.record_history.find({"patient_id": AISSATOU}, {"_id": 0}).sort("at", -1).to_list(5))
    assert len(rows) >= 1 and run(lambda db: db.record_history.count_documents({"patient_id": AISSATOU})) == before + 1
    h = rows[0]
    created["history"].append(h["id"])
    assert h["fields"] == ["antecedents"]
    assert "TEST_antecedent" not in str(h.get("enc")) and h.get("enc")
    r = doc.put(f"{BASE_URL}/api/records", json={**base, "antecedents": orig})
    assert r.status_code == 200 and r.json()["antecedents"] == orig
    rows = run(lambda db: db.record_history.find({"patient_id": AISSATOU}, {"_id": 0}).sort("at", -1).to_list(1))
    created["history"].append(rows[0]["id"])
    print("orig antecedents:", orig)


# Aucune modification -> aucune entrée d'historique
def test_record_noop_no_history(doc):
    rec = doc.get(f"{BASE_URL}/api/records/{AISSATOU}").json()
    base = {k: rec.get(k) for k in ("allergies", "no_known_allergy", "antecedents", "treatments", "blood_type", "pregnant", "due_date", "breastfeeding")}
    before = run(lambda db: db.record_history.count_documents({"patient_id": AISSATOU}))
    r = doc.put(f"{BASE_URL}/api/records", json={**base, "patient_id": AISSATOU})
    assert r.status_code == 200
    assert run(lambda db: db.record_history.count_documents({"patient_id": AISSATOU})) == before


# Patient sans partage : dossier limité
def test_mamadou_limited(doc):
    r = doc.get(f"{BASE_URL}/api/records/{MAMADOU}")
    print(r.status_code, {k: r.json().get(k) for k in ("access", "limited")} if r.status_code == 200 else r.text[:200])
    assert r.status_code in (200, 403)
    if r.status_code == 200:
        assert r.json()["access"] != "full"
