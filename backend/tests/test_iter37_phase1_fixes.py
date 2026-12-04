# Iteration 37: retest of iter36 fixes — PATCH /auth/me exclude_unset, suspend/reactivate status, today-elapsed slots in directory/KYB
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/backend/.env')
load_dotenv('/app/frontend/.env')
sys.path.insert(0, '/app/backend')
from auth import create_access_token  # noqa: E402

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]

DOCTOR_EMAIL = "dr.diallo@keneya.gn"
PATIENT_EMAIL = "patient@keneya.gn"
MARIAMA = "0c485e68-b77c-40e5-8703-c0270393a379"
ADMIN_EMAIL = "test_iter37_admin@keneya.gn"
MFA_FIELDS = {"mfa_enabled": "", "mfa_secret": "", "mfa_secret_pending": "", "mfa_last_counter": ""}
STATE = {}


def _user(email):
    return db.users.find_one({"email": email})


def _hdr(u):
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


def admin_h():
    return _hdr(_user(ADMIN_EMAIL))


@pytest.fixture(scope="module", autouse=True)
def setup_env():
    doc = _user(DOCTOR_EMAIL)
    pat = _user(PATIENT_EMAIL)
    STATE["doc_status"] = doc.get("account_status", "__missing__")
    STATE["mariama_status"] = db.doctors.find_one({"id": MARIAMA}).get("status")
    STATE["pat"] = {k: pat.get(k, "__missing__") for k in ("name", "phone", "birth_date", "notify_channel")}
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"mfa_enabled": True}})
    aid = db.users.insert_one({"email": ADMIN_EMAIL, "name": "TEST Admin37", "role": "admin", "mfa_enabled": True,
                               "token_version": 0}).inserted_id
    db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": ADMIN_EMAIL, "role": "ADMIN_STAFF", "is_active": True})
    pre_subs = [x["user_id"] for x in db.subscriptions.find({}, {"user_id": 1})]
    yield
    db.users.update_one({"_id": doc["_id"]}, {"$unset": MFA_FIELDS})
    if STATE["doc_status"] == "__missing__":
        db.users.update_one({"_id": doc["_id"]}, {"$unset": {"account_status": ""}})
    else:
        db.users.update_one({"_id": doc["_id"]}, {"$set": {"account_status": STATE["doc_status"]}})
    db.doctors.update_one({"id": MARIAMA}, {"$set": {"status": STATE["mariama_status"]}})
    for k, v in STATE["pat"].items():
        if v == "__missing__":
            db.users.update_one({"_id": pat["_id"]}, {"$unset": {k: ""}})
        else:
            db.users.update_one({"_id": pat["_id"]}, {"$set": {k: v}})
    db.admin_users.delete_many({"user_id": str(aid)})
    db.users.delete_one({"_id": aid})
    db.doctors.delete_many({"id": {"$regex": "^TEST_"}})
    db.slots.delete_many({"doctor_id": {"$regex": "^TEST_"}})
    db.subscriptions.delete_many({"user_id": {"$nin": pre_subs}})


# ---------- PATCH /auth/me partial ----------
class TestPatchMe:
    def test_name_only_keeps_other_fields(self):
        pat = _user(PATIENT_EMAIL)
        db.users.update_one({"_id": pat["_id"]}, {"$set": {"phone": "+224620000037", "birth_date": "1990-05-05", "notify_channel": "SMS"}})
        r = requests.patch(f"{BASE_URL}/api/auth/me", json={"name": "TEST Nom Partiel"}, headers=_hdr(pat))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["name"] == "TEST Nom Partiel"
        assert d["phone"] == "+224620000037"
        assert d["birth_date"] == "1990-05-05"
        assert d["notify_channel"] == "SMS"
        u = _user(PATIENT_EMAIL)
        assert u["phone"] == "+224620000037" and u["birth_date"] == "1990-05-05" and u["notify_channel"] == "SMS"

    def test_full_patch_still_works(self):
        pat = _user(PATIENT_EMAIL)
        r = requests.patch(f"{BASE_URL}/api/auth/me", json={"name": "TEST Nom Complet", "phone": "+224620000038",
                                                             "birth_date": "1991-06-06", "notify_channel": "EMAIL"}, headers=_hdr(pat))
        assert r.status_code == 200
        d = r.json()
        assert (d["phone"], d["birth_date"], d["notify_channel"]) == ("+224620000038", "1991-06-06", "EMAIL")

    def test_null_channel_keeps_channel(self):
        pat = _user(PATIENT_EMAIL)
        r = requests.patch(f"{BASE_URL}/api/auth/me", json={"name": "TEST Nom Complet", "notify_channel": None}, headers=_hdr(pat))
        assert r.status_code == 200 and r.json()["notify_channel"] == "EMAIL"

    def test_validation(self):
        pat = _user(PATIENT_EMAIL)
        assert requests.patch(f"{BASE_URL}/api/auth/me", json={}, headers=_hdr(pat)).status_code == 422
        assert requests.patch(f"{BASE_URL}/api/auth/me", json={"name": "TEST X", "notify_channel": "PIGEON"}, headers=_hdr(pat)).status_code == 422
        assert requests.patch(f"{BASE_URL}/api/auth/me", json={"name": "TEST X", "birth_date": "05/05/1990"}, headers=_hdr(pat)).status_code == 422


# ---------- Suspend / reactivate ----------
class TestSuspend:
    def test_reactivate_sets_active(self):
        r = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": True}, headers=admin_h())
        assert r.status_code == 200 and r.json()["kyb_status"] == "SUSPENDED"
        assert db.doctors.find_one({"id": MARIAMA})["status"] == "SUSPENDED"
        assert _user(DOCTOR_EMAIL)["account_status"] == "SUSPENDED"
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=_hdr(_user(DOCTOR_EMAIL))).status_code == 403
        assert requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").status_code == 404
        r2 = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": False}, headers=admin_h())
        assert r2.status_code == 200 and r2.json()["kyb_status"] == "VALIDATED"
        assert db.doctors.find_one({"id": MARIAMA})["status"] == "ACTIVE"
        assert _user(DOCTOR_EMAIL)["account_status"] == "ACTIVE"
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=_hdr(_user(DOCTOR_EMAIL))).status_code == 200
        assert requests.get(f"{BASE_URL}/api/doctors/{MARIAMA}").status_code == 200

    def test_revoked_stays_revoked(self):
        doc = _user(DOCTOR_EMAIL)
        db.users.update_one({"_id": doc["_id"]}, {"$set": {"account_status": "REVOKED"}})
        try:
            r = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": True}, headers=admin_h())
            assert r.status_code == 200
            assert _user(DOCTOR_EMAIL)["account_status"] == "REVOKED"
            r2 = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": False}, headers=admin_h())
            assert r2.status_code == 200
            assert _user(DOCTOR_EMAIL)["account_status"] == "REVOKED"
            assert requests.get(f"{BASE_URL}/api/auth/me", headers=_hdr(_user(DOCTOR_EMAIL))).status_code == 403
        finally:
            db.users.update_one({"_id": doc["_id"]}, {"$set": {"account_status": "ACTIVE"}})

    def test_non_admin_forbidden(self):
        r = requests.post(f"{BASE_URL}/api/admin/doctors/{MARIAMA}/suspend", json={"suspended": True}, headers=_hdr(_user(PATIENT_EMAIL)))
        assert r.status_code == 403


# ---------- Directory / KYB: elapsed today slots ----------
class TestElapsedSlots:
    def _make_doctor(self):
        did = "TEST_" + str(uuid.uuid4())
        db.doctors.insert_one({"id": did, "name": "Dr. TEST Elapsed", "specialty": "Médecine générale", "district": "Kaloum",
                               "photo_url": "https://example.com/p.jpg", "consultation_fee_gnf": 100000,
                               "is_verified_by_admin": True, "status": "ACTIVE", "created_at": datetime.now(timezone.utc).isoformat()})
        return did

    def test_only_elapsed_today_hidden(self):
        now = datetime.now(timezone.utc)
        if now.strftime("%H:%M") < "00:10":
            pytest.skip("too close to midnight")
        did = self._make_doctor()
        today = now.date().isoformat()
        db.slots.insert_one({"id": "TEST_" + str(uuid.uuid4()), "doctor_id": did, "date": today, "start_time": "00:01",
                             "end_time": "00:30", "is_booked": False})
        ids = [d["id"] for d in requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50, "q": "TEST Elapsed"}).json()["items"]]
        assert did not in ids
        assert requests.get(f"{BASE_URL}/api/doctors/{did}").status_code == 404
        assert requests.get(f"{BASE_URL}/api/slots", params={"doctor_id": did}).json()["items"] == []
        k = {d["id"]: d for d in requests.get(f"{BASE_URL}/api/admin/kyb", headers=admin_h()).json()["items"]}
        assert "créneaux" in k[did]["missing"], k[did]["missing"]
        # positive control: add a future slot -> visible, no 'créneaux' missing
        tomorrow = (now + timedelta(days=1)).date().isoformat()
        db.slots.insert_one({"id": "TEST_" + str(uuid.uuid4()), "doctor_id": did, "date": tomorrow, "start_time": "09:00",
                             "end_time": "09:30", "is_booked": False})
        ids = [d["id"] for d in requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50, "q": "TEST Elapsed"}).json()["items"]]
        assert did in ids
        k = {d["id"]: d for d in requests.get(f"{BASE_URL}/api/admin/kyb", headers=admin_h()).json()["items"]}
        assert k[did]["missing"] == []

    def test_directory_baseline(self):
        db.doctors.delete_many({"id": {"$regex": "^TEST_"}})
        db.slots.delete_many({"doctor_id": {"$regex": "^TEST_"}})
        r = requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50})
        assert r.status_code == 200 and r.json()["total"] == 8, r.json()["total"]
