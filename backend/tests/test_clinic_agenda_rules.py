# Clinique (barry) : arrivée interdite au médecin, start 403 avant infirmier, RDV même jour regroupé (409 same_day), suivi booked_by=clinic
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
CUSTOMER = {"2a44415d-0e33-47db-9464-90a7eac31e81", "403577ee-7c44-42ba-9f37-0d05dcde4865", "53fd1cef-42a7-45f3-9a4b-1a0bfa4359b5"}


def sess(email):
    if email not in TOKENS:
        pytest.skip("Run python3 /app/tests/gen_atla_tokens.py first")
    s = requests.Session()
    s.cookies.set("access_token", TOKENS[email]["access"])
    return s


def mdb():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def ctx():
    data = {"patients": [], "appts": [], "slots": []}
    sec = sess("toure.secretariat@atlantique.gn")
    r = sec.post(f"{API}/clinic/patients", json={"name": "TEST_Pytest Regroup", "phone": f"62097{uuid.uuid4().int % 10000:04d}", "idempotency_key": uuid.uuid4().hex})
    assert r.status_code == 200, r.text
    data["pid"] = r.json()["id"]
    data["patients"].append(data["pid"])
    now = datetime.now(timezone.utc).strftime("%H:%M")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    slots = sec.get(f"{API}/slots", params={"doctor_id": BARRY_DOC}).json()["items"]
    data["free"] = [s for s in slots if s["date"] == today and not s["is_booked"] and s["start_time"] > now]
    yield data
    db = mdb()
    from bson import ObjectId
    for aid in data["appts"]:
        assert aid not in CUSTOMER
        db.clinic_visits.delete_many({"appointment_id": aid})
        db.notifications.delete_many({"appointment_id": aid})
        db.appointments.delete_one({"id": aid})
    for sid in data["slots"]:
        db.slots.update_one({"id": sid}, {"$set": {"is_booked": False}})
    for pid in data["patients"]:
        db.clinic_visits.delete_many({"patient_id": pid})
        db.notifications.delete_many({"user_id": pid})
        db.users.delete_one({"_id": ObjectId(pid), "name": {"$regex": "^TEST_"}})


def today_row(aid):
    d = sess("barry.medecin@atlantique.gn").get(f"{API}/clinic/doctor/today").json()
    return d, next((a for a in d["appts"] if a["id"] == aid), None)


class TestClinicAgendaRules:
    def test_customer_case_grouped(self):
        d, a = today_row("53fd1cef-42a7-45f3-9a4b-1a0bfa4359b5")
        assert a and a["state"] == "regroupe" and a["grouped_with"] == "13:00"
        assert sum(x["state"] == "regroupe" for x in d["appts"]) >= 1

    def test_same_day_flow(self, ctx):
        if len(ctx["free"]) < 2:
            pytest.skip("Need 2 free future slots today")
        sec = sess("toure.secretariat@atlantique.gn")
        s1, s2 = ctx["free"][0], ctx["free"][1]
        r = sec.post(f"{API}/appointments/staff-book", json={"patient_id": ctx["pid"], "slot_id": s1["id"], "mode": "IN_PERSON", "reason": "TEST"})
        assert r.status_code == 200, r.text
        ctx["a1"] = r.json()["id"]
        ctx["appts"].append(ctx["a1"]); ctx["slots"].append(s1["id"])
        r = sec.post(f"{API}/appointments/staff-book", json={"patient_id": ctx["pid"], "slot_id": s2["id"], "mode": "IN_PERSON", "reason": "TEST"})
        assert r.status_code == 409, r.text
        det = r.json()["detail"]
        h, m = s1["start_time"].split(":")
        assert det["code"] == "same_day"
        assert det["message"] == f"Ce patient a déjà un rendez-vous aujourd'hui à {int(h)} h {m}. Continuer ?"
        r = sec.post(f"{API}/appointments/staff-book", json={"patient_id": ctx["pid"], "slot_id": s2["id"], "mode": "IN_PERSON", "reason": "TEST", "confirm_same_day": True})
        assert r.status_code == 200, r.text
        ctx["a2"] = r.json()["id"]
        ctx["appts"].append(ctx["a2"]); ctx["slots"].append(s2["id"])
        d, a1 = today_row(ctx["a1"])
        _, a2 = today_row(ctx["a2"])
        assert a1["state"] == "attendu" and a2["state"] == "regroupe" and a2["grouped_with"] == s1["start_time"]
        assert a1["visit_id"] == a2["visit_id"]
        n = mdb().clinic_visits.count_documents({"patient_id": ctx["pid"], "date": s1["date"]})
        assert n == 1, f"{n} visits for same patient same day"

    def test_doctor_cannot_mark_arrived(self, ctx):
        if "a1" not in ctx:
            pytest.skip("no appt")
        r = sess("barry.medecin@atlantique.gn").patch(f"{API}/appointments/{ctx['a1']}/status", json={"status": "ARRIVED"})
        assert r.status_code == 403, r.text

    def test_start_blocked_before_nurse(self, ctx):
        if "a1" not in ctx:
            pytest.skip("no appt")
        doc = sess("barry.medecin@atlantique.gn")
        _, a = today_row(ctx["a1"])
        assert a["visit_status"] == "a_venir"
        assert doc.post(f"{API}/clinic/visits/{a['visit_id']}/start").status_code == 403
        assert sess("toure.secretariat@atlantique.gn").post(f"{API}/clinic/visits/{a['visit_id']}/arrive").status_code == 200
        _, a = today_row(ctx["a1"])
        assert a["state"] == "infirmier"
        assert doc.post(f"{API}/clinic/visits/{a['visit_id']}/start").status_code == 403
        assert sess("conde.infirmerie@atlantique.gn").post(f"{API}/clinic/visits/{a['visit_id']}/status", json={"status": "prepare"}).status_code == 200
        _, a = today_row(ctx["a1"])
        assert a["state"] == "pret"
        # prêt lié à un RDV : pas dans walkins
        d, _ = today_row(ctx["a1"])
        assert a["visit_id"] not in [w["visit_id"] for w in d["walkins"]]

    def test_follow_up_by_clinic(self, ctx):
        if len(ctx["free"]) < 3:
            pytest.skip("Need 3rd free slot")
        db = mdb()
        src = db.appointments.find_one({"id": ctx.get("a1")}, {"_id": 0})
        if not src:
            pytest.skip("no appt")
        p2 = sess("toure.secretariat@atlantique.gn").post(f"{API}/clinic/patients", json={"name": "TEST_Pytest Suivi", "phone": f"62096{uuid.uuid4().int % 10000:04d}", "idempotency_key": uuid.uuid4().hex}).json()["id"]
        ctx["patients"].append(p2)
        aid = str(uuid.uuid4())
        s3 = ctx["free"][2]
        doc = {**src, "id": aid, "patient_id": p2, "patient_name": "TEST_Pytest Suivi", "start_time": s3["start_time"], "slot_id": s3["id"], "booked_by": "clinic", "type": "FOLLOW_UP"}
        db.appointments.insert_one(doc)
        ctx["appts"].append(aid)
        _, a = today_row(aid)
        assert a and a["by"] == "medecin_suivi"
