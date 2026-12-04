# Iteration 56 — Patient search security: followed-only name search, exact masked lookup, 20/h rate limit + SEARCH_LIMIT,
# PATIENT_SEARCH logging, staff-book gating, secretary clinic scope, walk-in PHONE_EXISTS masking
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TAG = uuid.uuid4().hex[:6]
NOW = datetime.now(timezone.utc).isoformat()
C = {"users": [], "doctors": [], "appts": [], "slots": [], "clinics": []}
# unique 9-digit phone for test patient, starting with 6 (Guinean)
PHONE_DIGITS = "69" + str(int(TAG, 16) % 10**7).zfill(7)
PHONE_FMT = f"+224 {PHONE_DIGITS[:3]} {PHONE_DIGITS[3:5]} {PHONE_DIGITS[5:7]} {PHONE_DIGITS[7:]}"


def _user(role, name, **extra):
    doc = {"email": f"test_{role}_{name.lower()}_{TAG}@example.com", "name": f"TEST_{name} {TAG}", "role": role,
           "token_version": 0, "account_status": "ACTIVE", "created_at": NOW, **extra}
    if role in ("doctor", "admin", "secretary"):
        doc["mfa_enabled"] = True
    doc["_id"] = db.users.insert_one(doc).inserted_id
    C["users"].append(doc["_id"])
    return doc


def _doctor(name, **extra):
    u = _user("doctor", name)
    d = {"id": f"test-doc-{name.lower()}-{TAG}", "user_id": str(u["_id"]), "name": f"Dr TEST_{name}_{TAG}",
         "specialty": "Test", "status": "ACTIVE", "is_verified_by_admin": True, **extra}
    db.doctors.insert_one(dict(d))
    C["doctors"].append(d["id"])
    return u, d


def _appt(doctor_id, pid):
    aid = f"test-appt-{uuid.uuid4().hex[:8]}"
    db.appointments.insert_one({"id": aid, "doctor_id": doctor_id, "patient_id": pid, "status": "PAST",
                                "date": "2025-11-01", "start_time": "09:00", "created_at": NOW})
    C["appts"].append(aid)


def _slot(doctor_id):
    sid = f"test-slot-{uuid.uuid4().hex[:8]}"
    db.slots.insert_one({"id": sid, "doctor_id": doctor_id, "date": "2025-12-01", "start_time": "09:00",
                         "end_time": "09:30", "is_booked": False})
    C["slots"].append(sid)
    return sid


def _client(u):
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], 0))
    return s


@pytest.fixture(scope="module")
def ctx():
    A, Ad = _doctor("A")
    B, Bd = _doctor("B", clinic_id=f"test-clinic-{TAG}")
    Lim, Limd = _doctor("Lim")
    Bk, Bkd = _doctor("Bk")
    W, Wd = _doctor("W")
    _doctor("O", clinic_id=f"test-clinic-other-{TAG}")  # other clinic needs an active doctor (else 402 subscription lock)
    sec = _user("secretary", "Sec", clinic_id=f"test-clinic-{TAG}")
    sec_other = _user("secretary", "SecO", clinic_id=f"test-clinic-other-{TAG}")
    adm = _user("admin", "Adm")
    P = _user("patient", f"Mariama TESTCAMARA{TAG}", phone=PHONE_FMT, birth_date="1990-01-01")
    P2 = _user("patient", f"Fode TESTBAH{TAG}", phone="+224 698 000 " + TAG[:3].translate(str.maketrans("abcdef", "123456")),
               birth_date="1985-05-05")
    _appt(Bd["id"], str(P["_id"]))
    yield dict(A=A, Ad=Ad, B=B, Bd=Bd, Lim=Lim, Bk=Bk, Bkd=Bkd, W=W, Wd=Wd, sec=sec, sec_other=sec_other, adm=adm, P=P, P2=P2)
    uids = [str(u) for u in C["users"]]
    created = [u["_id"] for u in db.users.find({"created_by": {"$in": uids}}, {"_id": 1})]
    db.users.delete_many({"_id": {"$in": C["users"] + created}})
    db.doctors.delete_many({"id": {"$in": C["doctors"]}})
    db.appointments.delete_many({"$or": [{"id": {"$in": C["appts"]}}, {"doctor_id": {"$in": C["doctors"]}}]})
    db.slots.delete_many({"id": {"$in": C["slots"]}})
    db.patient_lookups.delete_many({"user_id": {"$in": uids}})
    db.admin_audit_logs.delete_many({"actor_id": {"$in": uids}})
    db.record_access_log.delete_many({"doctor_user_id": {"$in": uids}})


# --- Name search restricted to followed patients
class TestNameSearch:
    def test_doctor_a_cannot_see_patient_of_b(self, ctx):
        r = _client(ctx["A"]).get(f"{BASE_URL}/patients/search", params={"name": ctx["P"]["name"]})
        assert r.status_code == 200, r.text
        assert r.json()["items"] == []

    def test_doctor_b_sees_own_patient(self, ctx):
        r = _client(ctx["B"]).get(f"{BASE_URL}/patients/search", params={"name": ctx["P"]["name"]})
        assert r.status_code == 200
        items = r.json()["items"]
        assert [i["id"] for i in items] == [str(ctx["P"]["_id"])]
        assert items[0]["phone"] == PHONE_FMT

    def test_doctor_a_partial_phone_search_no_leak(self, ctx):
        r = _client(ctx["A"]).get(f"{BASE_URL}/patients/search", params={"phone": PHONE_DIGITS[:6]})
        assert r.status_code == 200
        assert str(ctx["P"]["_id"]) not in [i["id"] for i in r.json()["items"]]

    def test_admin_forbidden_on_search_and_lookup(self, ctx):
        s = _client(ctx["adm"])
        assert s.get(f"{BASE_URL}/patients/search", params={"name": "TEST"}).status_code == 403
        assert s.get(f"{BASE_URL}/patients/lookup", params={"phone": PHONE_DIGITS}).status_code == 403

    def test_secretary_sees_clinic_doctor_patient(self, ctx):
        r = _client(ctx["sec"]).get(f"{BASE_URL}/patients/search", params={"name": ctx["P"]["name"]})
        assert r.status_code == 200
        assert [i["id"] for i in r.json()["items"]] == [str(ctx["P"]["_id"])]

    def test_other_clinic_secretary_sees_nothing(self, ctx):
        r = _client(ctx["sec_other"]).get(f"{BASE_URL}/patients/search", params={"name": ctx["P"]["name"]})
        assert r.status_code == 200
        assert r.json()["items"] == []

    def test_name_search_logged(self, ctx):
        n = db.admin_audit_logs.count_documents({"actor_id": str(ctx["A"]["_id"]), "action_type": "PATIENT_SEARCH"})
        assert n >= 2


# --- Exact masked lookup
class TestLookup:
    @pytest.mark.parametrize("fmt", ["digits", "plus224", "spaced", "224"])
    def test_exact_phone_masked(self, ctx, fmt):
        phone = {"digits": PHONE_DIGITS, "plus224": "+224" + PHONE_DIGITS, "spaced": PHONE_FMT, "224": "224" + PHONE_DIGITS}[fmt]
        r = _client(ctx["A"]).get(f"{BASE_URL}/patients/lookup", params={"phone": phone})
        assert r.status_code == 200, r.text
        p = r.json()["patient"]
        assert p is not None
        assert set(p.keys()) == {"id", "name", "masked"}
        assert p["id"] == str(ctx["P"]["_id"]) and p["masked"] is True
        assert p["name"] == f"Test_mariama {TAG[0].upper()}." or p["name"].endswith(".")
        assert PHONE_DIGITS not in r.text and "1990" not in r.text and "example.com" not in r.text

    def test_partial_phone_none(self, ctx):
        r = _client(ctx["A"]).get(f"{BASE_URL}/patients/lookup", params={"phone": PHONE_DIGITS[:7]})
        assert r.status_code == 200 and r.json()["patient"] is None

    def test_email_exact_case_insensitive(self, ctx):
        r = _client(ctx["A"]).get(f"{BASE_URL}/patients/lookup", params={"email": ctx["P"]["email"].upper()})
        assert r.status_code == 200
        assert r.json()["patient"]["id"] == str(ctx["P"]["_id"])
        assert set(r.json()["patient"].keys()) == {"id", "name", "masked"}

    def test_partial_email_none(self, ctx):
        r = _client(ctx["A"]).get(f"{BASE_URL}/patients/lookup", params={"email": ctx["P"]["email"][:-4]})
        assert r.status_code == 200 and r.json()["patient"] is None

    def test_lookups_logged_found_and_not(self, ctx):
        logs = list(db.admin_audit_logs.find({"actor_id": str(ctx["A"]["_id"]), "action_type": "PATIENT_SEARCH",
                                              "details": {"$regex": "exact"}}))
        assert any(l["target_id"] == str(ctx["P"]["_id"]) and "trouvé" in l["details"] for l in logs)
        assert any(l["target_id"] is None and "aucun résultat" in l["details"] for l in logs)


# --- Rate limit 20/h then 429 and one SEARCH_LIMIT alert
class TestRateLimit:
    def test_21st_lookup_429_single_alert(self, ctx):
        s = _client(ctx["Lim"])
        codes = [s.get(f"{BASE_URL}/patients/lookup", params={"phone": f"6990000{i:02d}"}).status_code for i in range(20)]
        assert codes == [200] * 20
        r = s.get(f"{BASE_URL}/patients/lookup", params={"phone": PHONE_DIGITS})
        assert r.status_code == 429
        assert s.get(f"{BASE_URL}/patients/lookup", params={"phone": PHONE_DIGITS}).status_code == 429
        uid = str(ctx["Lim"]["_id"])
        assert db.admin_audit_logs.count_documents({"actor_id": uid, "action_type": "SEARCH_LIMIT"}) == 1
        assert db.admin_audit_logs.count_documents({"actor_id": uid, "action_type": "PATIENT_SEARCH"}) == 20


# --- staff-book gating
class TestStaffBook:
    def test_not_followed_403_then_after_lookup_ok(self, ctx):
        s = _client(ctx["Bk"])
        sid = _slot(ctx["Bkd"]["id"])
        pid = str(ctx["P2"]["_id"])
        r = s.post(f"{BASE_URL}/appointments/staff-book", json={"patient_id": pid, "slot_id": sid})
        assert r.status_code == 403, r.text
        lk = s.get(f"{BASE_URL}/patients/lookup", params={"phone": ctx["P2"]["phone"]})
        assert lk.status_code == 200 and lk.json()["patient"]["id"] == pid
        r = s.post(f"{BASE_URL}/appointments/staff-book", json={"patient_id": pid, "slot_id": sid})
        assert r.status_code == 200, r.text
        assert r.json()["patient_id"] == pid and r.json()["doctor_id"] == ctx["Bkd"]["id"]
        # now followed -> name search shows it
        r = s.get(f"{BASE_URL}/patients/search", params={"name": ctx["P2"]["name"]})
        assert [i["id"] for i in r.json()["items"]] == [pid]

    def test_other_doctor_lookup_does_not_grant(self, ctx):
        # Doctor A looked up P earlier; Doctor W did not -> W cannot book P
        s = _client(ctx["W"])
        sid = _slot(ctx["Wd"]["id"])
        r = s.post(f"{BASE_URL}/appointments/staff-book", json={"patient_id": str(ctx["P"]["_id"]), "slot_id": sid})
        assert r.status_code == 403

    def test_unknown_patient_404(self, ctx):
        r = _client(ctx["Bk"]).post(f"{BASE_URL}/appointments/staff-book",
                                    json={"patient_id": "000000000000000000000000", "slot_id": "x"})
        assert r.status_code == 404


# --- Walk-in new with existing phone
class TestWalkin:
    def test_existing_phone_409_masked(self, ctx):
        s = _client(ctx["W"])
        r = s.post(f"{BASE_URL}/walkin/new", json={"first_name": "Autre", "last_name": "Nom", "birth_date": "2000-01-01",
                                                  "phone": PHONE_DIGITS})
        assert r.status_code == 409, r.text
        d = r.json()["detail"]
        assert d["code"] == "PHONE_EXISTS"
        assert set(d["patient"].keys()) == {"id", "name", "masked"}
        assert d["patient"]["id"] == str(ctx["P"]["_id"])
        assert "1990" not in r.text and "example.com" not in r.text and PHONE_DIGITS not in r.text
        assert db.patient_lookups.count_documents({"user_id": str(ctx["W"]["_id"])}) == 1
