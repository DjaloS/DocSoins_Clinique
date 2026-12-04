# Iteration 55 — Medical record access control (care consent, code, revoke, emergency, limited access, admin, walk-in, claim)
import os
import sys
import uuid
from datetime import datetime, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from auth import create_access_token  # noqa: E402
from security import encrypt_json  # noqa: E402
from routers.care import _hash as care_hash  # noqa: E402
from routers.claim import _hash as claim_hash  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TAG = uuid.uuid4().hex[:6]
NOW = datetime.now(timezone.utc).isoformat()
CREATED = {"users": [], "doctors": [], "patients": []}


def _user(role, name, **extra):
    doc = {"email": f"test_{role}_{name.lower()}_{TAG}@example.com", "name": f"TEST_{name}_{TAG}", "role": role,
           "token_version": 0, "account_status": "ACTIVE", "created_at": NOW, **extra}
    if role in ("doctor", "admin"):
        doc["mfa_enabled"] = True
    doc["_id"] = db.users.insert_one(doc).inserted_id
    CREATED["users"].append(doc["_id"])
    return doc


def _doctor(name):
    u = _user("doctor", name)
    d = {"id": f"test-doc-{name.lower()}-{TAG}", "user_id": str(u["_id"]), "name": f"Dr TEST_{name}_{TAG}",
         "specialty": "Test", "status": "ACTIVE"}
    db.doctors.insert_one(dict(d))
    CREATED["doctors"].append(d["id"])
    return u, d


def _client(u):
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return s


@pytest.fixture(scope="module")
def ctx():
    A, Ad = _doctor("A")          # appointment link only
    B, Bd = _doctor("B")          # no link -> code flow
    C, Cd = _doctor("C")          # emergency
    O, Od = _doctor("O")          # "other" author of notes
    adm = _user("admin", "Adm")
    db.admin_users.insert_one({"user_id": str(adm["_id"]), "is_active": True, "email": adm["email"], "test_tag": TAG})
    P = _user("patient", "P", phone="+224 620 00 00 00")
    pid = str(P["_id"])
    db.appointments.insert_one({"id": f"test-appt-{TAG}", "doctor_id": Ad["id"], "patient_id": pid, "status": "CONFIRMED",
                                "reason": "TEST_motif", "date": "2026-01-10", "start_time": "10:00", "created_at": NOW})
    fields = {"allergies": ["TEST_ALLERGY"], "antecedents": "TEST_ANTECEDENTS", "treatments": "TEST_TREATMENTS",
              "blood_type": "O+", "vitals": {}, "pregnant": False, "due_date": None, "breastfeeding": False}
    note = lambda uid, nm, txt: {"id": str(uuid.uuid4()), "date": NOW, "doctor_name": nm, "doctor_user_id": uid,
                                 "fields": {k: encrypt_json(v) for k, v in {"note": txt, "diagnosis": "", "motif": "", "icd10": ""}.items()}}
    db.patient_records.insert_one({"id": f"test-rec-{TAG}", "patient_id": pid, "patient_name": P["name"],
                                   "fields": {k: encrypt_json(v) for k, v in fields.items()},
                                   "clinical_notes": [note(str(O["_id"]), Od["name"], "OTHER_NOTE"), note(str(A["_id"]), Ad["name"], "A_NOTE")],
                                   "vitals_history": [], "updated_at": NOW})
    rx = lambda uid, code: {"id": f"test-rx-{code}-{TAG}", "code": f"TST{code}{TAG}", "content_hash": "x", "doctor_id": uid,
                            "patient_id": pid, "encrypted_items": encrypt_json([{"name": code}]), "status": "ISSUED", "created_at": NOW}
    db.prescriptions.insert_many([rx(str(A["_id"]), "A"), rx(str(O["_id"]), "O")])
    rep = lambda uid, nm, k: {"id": f"test-rep-{k}-{TAG}", "patient_id": pid, "doctor_user_id": uid, "doctor_name": nm,
                              "kind": "compte_rendu", "status": "VALIDATED", "enc": encrypt_json([{"title": "T", "text": k}]),
                              "versions": [{"version": 1, "validated_at": NOW, "signature_hash": "h", "enc": encrypt_json([{"title": "T", "text": k}])}],
                              "created_at": NOW}
    db.medical_reports.insert_many([rep(str(A["_id"]), Ad["name"], "A"), rep(str(O["_id"]), Od["name"], "O")])
    data = dict(A=A, Ad=Ad, B=B, Bd=Bd, C=C, Cd=Cd, O=O, Od=Od, adm=adm, P=P, pid=pid)
    yield data
    # cleanup only what we created
    pids = [pid] + CREATED["patients"]
    uids = [str(x) for x in CREATED["users"]]
    for coll in ("record_shares", "care_codes", "record_access_log", "emergency_access", "appointments", "prescriptions",
                 "medical_reports", "patient_records", "claim_codes", "consultations"):
        db[coll].delete_many({"patient_id": {"$in": pids}})
    db.claim_codes.delete_many({"walkin_id": {"$in": pids}})
    db.users.delete_many({"_id": {"$in": CREATED["users"] + [ObjectId(x) for x in CREATED["patients"]]}})
    db.doctors.delete_many({"id": {"$in": CREATED["doctors"]}})
    db.admin_users.delete_many({"test_tag": TAG})
    db.subscriptions.delete_many({"user_id": {"$in": uids}})
    db.notifications.delete_many({"user_id": {"$in": uids + pids}})


class TestCareAccess:
    # No link -> 403 everywhere
    def test_01_no_link_forbidden(self, ctx):
        b = _client(ctx["B"])
        for p in (f"/records/{ctx['pid']}", f"/prescriptions/patient/{ctx['pid']}", f"/reports/patient/{ctx['pid']}"):
            r = b.get(BASE_URL + p)
            assert r.status_code == 403, (p, r.status_code, r.text)

    # Code request / wrong / right
    def test_02_code_flow(self, ctx):
        b, pid = _client(ctx["B"]), ctx["pid"]
        r = b.post(BASE_URL + "/care/code/request", json={"patient_id": pid})
        assert r.status_code == 200, r.text
        assert "expires_at" in r.json() and "email_sent" in r.json()
        print("email_sent:", r.json()["email_sent"])
        db.care_codes.update_one({"patient_id": pid, "doctor_user_id": str(ctx["B"]["_id"]), "used": False},
                                 {"$set": {"code_hash": care_hash(pid, "123456")}})
        r = b.post(BASE_URL + "/care/code/verify", json={"patient_id": pid, "code": "000000"})
        assert r.status_code == 400
        r = b.post(BASE_URL + "/care/code/verify", json={"patient_id": pid, "code": "123456"})
        assert r.status_code == 200 and r.json()["basis"] == "code"
        r = b.get(BASE_URL + f"/records/{pid}")
        j = r.json()
        assert r.status_code == 200 and j["access"] == "full" and j["access_basis"] == "code"
        assert j["antecedents"] == "TEST_ANTECEDENTS" and len(j["clinical_notes"]) == 2
        rx = b.get(BASE_URL + f"/prescriptions/patient/{pid}").json()["items"]
        assert len(rx) == 2
        # code reuse must fail
        r = b.post(BASE_URL + "/care/code/verify", json={"patient_id": pid, "code": "123456"})
        assert r.status_code == 400

    # Patient lists & revokes
    def test_03_revoke(self, ctx):
        p, b, pid = _client(ctx["P"]), _client(ctx["B"]), ctx["pid"]
        items = p.get(BASE_URL + "/care/shares").json()["items"]
        mine = [i for i in items if i["doctor_id"] == ctx["Bd"]["id"]]
        assert mine and mine[0]["basis"] == "code" and mine[0]["revocable"] and mine[0]["since"]
        appt = [i for i in items if i["doctor_id"] == ctx["Ad"]["id"]]
        assert appt and appt[0]["level"] == "limited" and not appt[0]["revocable"]
        r = p.delete(BASE_URL + f"/care/shares/{ctx['Bd']['id']}")
        assert r.status_code == 200
        assert b.get(BASE_URL + f"/records/{pid}").status_code == 403
        assert b.get(BASE_URL + f"/prescriptions/patient/{pid}").status_code == 403
        log = p.get(BASE_URL + "/care/access-log").json()["items"]
        assert any(i["what"] == "Accès retiré par vous" for i in log)
        assert all("doctor_user_id" not in i for i in log)

    # Appointment-only => limited
    def test_04_limited_read(self, ctx):
        a, pid = _client(ctx["A"]), ctx["pid"]
        j = a.get(BASE_URL + f"/records/{pid}").json()
        assert j["access"] == "limited" and j["access_basis"] == "appointment"
        assert j["allergies"] == ["TEST_ALLERGY"]
        assert j["antecedents"] == "" and j["treatments"] == "" and j["blood_type"] is None
        assert [n["note"] for n in j["clinical_notes"]] == ["A_NOTE"]
        assert j.get("motif") == "TEST_motif"
        rx = a.get(BASE_URL + f"/prescriptions/patient/{pid}").json()["items"]
        assert [x["id"] for x in rx] == [f"test-rx-A-{TAG}"]
        reps = a.get(BASE_URL + f"/reports/patient/{pid}").json()["items"]
        assert [x["id"] for x in reps] == [f"test-rep-A-{TAG}"]
        assert a.get(BASE_URL + f"/reports/test-rep-O-{TAG}/document").status_code == 403
        assert a.get(BASE_URL + f"/reports/test-rep-A-{TAG}/document").status_code == 200

    def test_05_limited_write_preserves(self, ctx):
        a, pid = _client(ctx["A"]), ctx["pid"]
        r = a.put(BASE_URL + "/records", json={"patient_id": pid, "allergies": ["TEST_ALLERGY", "TEST_NEW"],
                                                 "antecedents": "", "treatments": "", "blood_type": None,
                                                 "vitals": {"tension": "12/8"}})
        assert r.status_code == 200, r.text
        assert r.json()["access"] == "limited"
        own = _client(ctx["P"]).get(BASE_URL + f"/records/{pid}").json()
        assert own["access"] == "owner"
        assert own["antecedents"] == "TEST_ANTECEDENTS" and own["treatments"] == "TEST_TREATMENTS" and own["blood_type"] == "O+"
        assert own["allergies"] == ["TEST_ALLERGY", "TEST_NEW"]
        assert len(own["clinical_notes"]) == 2
        # limited doctor sees his vitals history entry only
        j = a.get(BASE_URL + f"/records/{pid}").json()
        assert len(j["vitals_history"]) == 1

    # Emergency
    def test_06_emergency(self, ctx):
        c, p, pid = _client(ctx["C"]), _client(ctx["P"]), ctx["pid"]
        assert c.post(BASE_URL + "/care/emergency", json={"patient_id": pid, "reason": "court"}).status_code == 422
        assert c.post(BASE_URL + "/care/emergency", json={"patient_id": pid, "reason": "          x"}).status_code == 422
        r = c.post(BASE_URL + "/care/emergency", json={"patient_id": pid, "reason": "TEST_patient inconscient urgences"})
        assert r.status_code == 200 and "expires_at" in r.json()
        j = c.get(BASE_URL + f"/records/{pid}").json()
        assert j["access"] == "full" and j["access_basis"] == "emergency"
        items = p.get(BASE_URL + "/care/shares").json()["items"]
        em = [i for i in items if i["doctor_id"] == ctx["Cd"]["id"]]
        assert em and em[0]["basis"] == "emergency" and em[0]["revocable"] and "TEST_patient" in em[0]["reason"]
        log = p.get(BASE_URL + "/care/access-log").json()["items"]
        assert any(i["basis"] == "emergency" and i.get("reason") for i in log)
        assert p.delete(BASE_URL + f"/care/shares/{ctx['Cd']['id']}").status_code == 200
        assert c.get(BASE_URL + f"/records/{pid}").status_code == 403

    # Admin
    def test_07_admin_denied(self, ctx):
        ad, pid = _client(ctx["adm"]), ctx["pid"]
        assert ad.get(BASE_URL + "/auth/me").status_code == 200
        for path in (f"/records/{pid}", f"/prescriptions/patient/{pid}", f"/reports/patient/{pid}",
                     f"/reports/test-rep-A-{TAG}/document", f"/prescriptions/test-rx-A-{TAG}/document"):
            r = ad.get(BASE_URL + path)
            assert r.status_code == 403, (path, r.status_code)
        r = ad.put(BASE_URL + "/records", json={"patient_id": pid})
        assert r.status_code == 403
        r = ad.post(BASE_URL + "/care/code/request", json={"patient_id": pid})
        assert r.status_code == 403

    # Walk-in managed + phone claim
    def test_08_walkin_and_claim(self, ctx):
        a, b = _client(ctx["A"]), _client(ctx["B"])
        r = a.post(BASE_URL + "/patients", json={"first_name": "TEST_Walk", "last_name": f"In{TAG}", "birth_date": "1990-01-01",
                                                  "phone": "+224 621 55 44 33"})
        assert r.status_code == 200, r.text
        wid = r.json()["id"]
        CREATED["patients"].append(wid)
        j = a.get(BASE_URL + f"/records/{wid}").json()
        assert j["access"] == "full" and j["access_basis"] == "managed"
        assert b.get(BASE_URL + f"/records/{wid}").status_code == 403
        # write a note as managing doctor
        assert a.post(BASE_URL + "/records/note", json={"patient_id": wid, "note": "WALKIN_NOTE"}).status_code == 200
        # patient registers with same phone (new account)
        newp = _user("patient", "Claimer", phone="621554433")
        np_ = _client(newp)
        cand = np_.get(BASE_URL + "/patients/claim").json()["candidate"]
        assert cand and cand["doctor_name"] == ctx["Ad"]["name"]
        r = np_.post(BASE_URL + "/patients/claim/request")
        assert r.status_code == 200, r.text
        db.claim_codes.update_one({"walkin_id": wid, "used": False}, {"$set": {"code_hash": claim_hash("654321", wid)}})
        assert np_.post(BASE_URL + "/patients/claim/verify", json={"code": "111111"}).status_code == 400
        r = np_.post(BASE_URL + "/patients/claim/verify", json={"code": "654321"})
        assert r.status_code == 200, r.text
        assert db.users.find_one({"_id": newp["_id"]}) is None
        merged = db.users.find_one({"_id": ObjectId(wid)})
        assert merged["email"] == newp["email"] and merged.get("claimed_at") and not merged.get("walk_in")
        j = a.get(BASE_URL + f"/records/{wid}").json()
        assert j["access"] == "full" and j["access_basis"] == "created"
        mp = requests.Session()
        mp.cookies.set("access_token", create_access_token(wid, merged["email"], "patient", merged.get("token_version", 0)))
        items = mp.get(BASE_URL + "/care/shares").json()["items"]
        cr = [i for i in items if i["doctor_id"] == ctx["Ad"]["id"]]
        assert cr and cr[0]["basis"] == "created" and cr[0]["revocable"]
        own = mp.get(BASE_URL + f"/records/{wid}").json()
        assert any(n["note"] == "WALKIN_NOTE" for n in own["clinical_notes"])
        assert mp.delete(BASE_URL + f"/care/shares/{ctx['Ad']['id']}").status_code == 200
        assert a.get(BASE_URL + f"/records/{wid}").status_code == 403
