# Clinique : GET /api/clinic/doctor/today (RDV du jour, états attendu → infirmier → prêt → vu, compteurs, droits)
# Prérequis : python3 /app/tests/gen_atla_tokens.py (génère /tmp/atla_tokens.json)
import json
import os
import uuid
from datetime import datetime, timezone

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
API = f"{BASE_URL}/api"
BARRY_DOC = "8dedf8ac-b277-4260-8f3b-7315612070c1"
TOKENS = json.load(open("/tmp/atla_tokens.json")) if os.path.exists("/tmp/atla_tokens.json") else {}


def sess(email):
    if email not in TOKENS:
        pytest.skip("Run python3 /app/tests/gen_atla_tokens.py first")
    s = requests.Session()
    s.cookies.set("access_token", TOKENS[email]["access"])
    return s


@pytest.fixture(scope="module")
def created():
    data = {"patients": [], "appts": [], "slots": []}
    yield data
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    from bson import ObjectId
    for aid in data["appts"]:
        db.clinic_visits.delete_many({"appointment_id": aid})
        db.appointments.delete_one({"id": aid})
    for sid in data["slots"]:
        db.slots.update_one({"id": sid}, {"$set": {"is_booked": False}})
    for pid in data["patients"]:
        db.clinic_visits.delete_many({"patient_id": pid})
        db.notifications.delete_many({"user_id": pid})
        db.users.delete_one({"_id": ObjectId(pid), "name": {"$regex": "^TEST_"}})


class TestDoctorTodayAccess:
    def test_barry_shape(self):
        r = sess("barry.medecin@atlantique.gn").get(f"{API}/clinic/doctor/today")
        assert r.status_code == 200
        d = r.json()
        for k in ("waiting", "nurse", "expected", "appts", "date"):
            assert k in d
        for a in d["appts"]:
            assert a["state"] in ("attendu", "infirmier", "pret", "vu", "termine", "regroupe")
            assert a["by"] in ("medecin", "medecin_suivi", "secretariat")
        assert d["expected"] == sum(a["state"] == "attendu" for a in d["appts"])
        assert d["nurse"] == sum(a["state"] == "infirmier" for a in d["appts"])

    def test_soumah_sees_no_barry_appts(self):
        r = sess("soumah.medecin@atlantique.gn").get(f"{API}/clinic/doctor/today")
        assert r.status_code == 200
        assert r.json()["appts"] == []

    @pytest.mark.parametrize("email", ["bah.infirmerie@atlantique.gn", "keita.labo@atlantique.gn", "sow.pharmacie@atlantique.gn",
                                       "toure.secretariat@atlantique.gn", "conde.infirmerie@atlantique.gn"])
    def test_non_doctor_403(self, email):
        assert sess(email).get(f"{API}/clinic/doctor/today").status_code == 403


class TestDoctorTodayFlow:
    def test_flow(self, created):
        sec, doc = sess("toure.secretariat@atlantique.gn"), sess("barry.medecin@atlantique.gn")
        r = sec.post(f"{API}/clinic/patients", json={"name": "TEST_Pytest Flow", "phone": f"62098{uuid.uuid4().int % 10000:04d}", "idempotency_key": uuid.uuid4().hex})
        assert r.status_code == 200
        pid = r.json()["id"]
        created["patients"].append(pid)
        now = datetime.now(timezone.utc).strftime("%H:%M")
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        slots = doc.get(f"{API}/slots", params={"doctor_id": BARRY_DOC}).json()["items"]
        free = [s for s in slots if s["date"] == today and not s["is_booked"] and s["start_time"] > now]
        if not free:
            pytest.skip("No free future slot today for barry")
        r = sec.post(f"{API}/appointments/staff-book", json={"patient_id": pid, "slot_id": free[0]["id"], "mode": "IN_PERSON", "reason": "TEST"})
        assert r.status_code == 200, r.text
        aid = r.json()["id"]
        created["appts"].append(aid)
        created["slots"].append(free[0]["id"])

        def row():
            d = doc.get(f"{API}/clinic/doctor/today").json()
            return d, next(a for a in d["appts"] if a["id"] == aid)
        d, a = row()
        assert a["state"] == "attendu" and a["by"] == "secretariat" and a["visit_status"] == "a_venir"
        assert sec.post(f"{API}/clinic/visits/{a['visit_id']}/arrive").status_code == 200
        d, a = row()
        assert a["state"] == "infirmier" and a["arrived_at"]
        w0 = d["waiting"]
        assert sess("conde.infirmerie@atlantique.gn").post(f"{API}/clinic/visits/{a['visit_id']}/status", json={"status": "prepare"}).status_code == 200
        d, a = row()
        assert a["state"] == "pret"
        assert d["waiting"] == w0 + 1
