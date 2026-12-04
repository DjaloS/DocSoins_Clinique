# Iteration 96 : retest suppression du compte (cooldown 429, recherche médecin sans comptes DELETION_PENDING, flux complet, réactivation, Google).
# Pré-requis : docs-source/patient_seed.py (+ tests/iter96_extra_docs_seed.py). Lancer avec -n 0 (tests séquentiels, état partagé).
import asyncio
import hashlib
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = f"{BASE_URL}/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = os.environ["SEED_USER_PASSWORD"].strip('"')
H = hashlib.sha256(b"123456").hexdigest()
S = {"start": datetime.now(timezone.utc).isoformat()}


def login(email):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": PWD})
    assert r.status_code == 200, r.text
    return s, r.json()


def bearer(uid):
    from auth import create_access_token
    u = DB.users.find_one({"_id": ObjectId(uid)})
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + create_access_token(uid, u["email"], u["role"], u.get("token_version", 0))
    return s


@pytest.fixture(scope="module", autouse=True)
def ctx():
    S["pat"], _ = login("patient@keneya.gn")
    S["doc"], _ = login("dr.diallo@keneya.gn")
    S["pid"] = S["pat"].get(f"{API}/auth/me").json()["id"]
    yield
    if DB.users.find_one({"_id": ObjectId(S["pid"])}).get("account_status") == "DELETION_PENDING":
        login("patient@keneya.gn")
    for uid in S.get("test_uids", []):
        DB.users.delete_one({"_id": ObjectId(uid)})


# --- Recherche médecin : patient visible avant suppression
def test_search_finds_active_patient():
    r = S["doc"].get(f"{API}/patients/search", params={"name": "Aboubacar"})
    assert r.status_code == 200, r.text
    assert any(i["id"] == S["pid"] for i in r.json()["items"])


# --- Cooldown 60 s sur la demande de code
def test_request_code_twice_429():
    r1 = S["pat"].post(f"{API}/account/deletion/request", json={"confirm": "SUPPRIMER"})
    assert r1.status_code == 200, r1.text
    assert r1.json()["sent_to"] == "patient@keneya.gn"
    r2 = S["pat"].post(f"{API}/account/deletion/request", json={"confirm": "SUPPRIMER"})
    assert r2.status_code == 429, r2.text
    assert "Patientez une minute" in r2.json()["detail"]


def test_wrong_word_still_400_before_cooldown():
    assert S["pat"].post(f"{API}/account/deletion/request", json={"confirm": "oui"}).status_code == 400


def test_confirm_wrong_then_ok():
    DB.users.update_one({"_id": ObjectId(S["pid"])}, {"$set": {"deletion_code.hash": H}})
    assert S["pat"].post(f"{API}/account/deletion/confirm", json={"code": "000000"}).status_code == 400
    S["upcoming"] = [a["id"] for a in DB.appointments.find({"patient_id": S["pid"], "status": {"$in": ["PENDING", "CONFIRMED"]},
                                                             "date": {"$gte": datetime.now(timezone.utc).strftime("%Y-%m-%d")}})]
    r = S["pat"].post(f"{API}/account/deletion/confirm", json={"code": "123456"})
    assert r.status_code == 200, r.text
    u = DB.users.find_one({"_id": ObjectId(S["pid"])})
    assert u["account_status"] == "DELETION_PENDING" and "deletion_code" not in u
    for a in DB.appointments.find({"id": {"$in": S["upcoming"]}}):
        assert a["status"] == "CANCELLED"


def test_old_session_401():
    assert S["pat"].get(f"{API}/auth/me").status_code == 401


def test_search_excludes_pending_name():
    r = S["doc"].get(f"{API}/patients/search", params={"name": "Aboubacar"})
    assert r.status_code == 200
    assert all(i["id"] != S["pid"] for i in r.json()["items"])


def test_search_excludes_pending_birth_date_and_phone():
    u = DB.users.find_one({"_id": ObjectId(S["pid"])})
    if u.get("birth_date"):
        r = S["doc"].get(f"{API}/patients/search", params={"birth_date": u["birth_date"]})
        assert S["pid"] not in r.text
    digits = "".join(c for c in (u.get("phone") or "") if c.isdigit())
    if len(digits) >= 4:
        r = S["doc"].get(f"{API}/patients/search", params={"phone": digits[-6:]})
        assert S["pid"] not in r.text


def test_exact_lookup_excludes_pending():
    r = S["doc"].get(f"{API}/patients/lookup", params={"email": "patient@keneya.gn"})
    assert r.status_code == 200
    assert r.json()["patient"] is None


def test_doctor_record_blocked():
    r = S["doc"].get(f"{API}/records/{S['pid']}")
    assert r.status_code == 403


def test_relogin_reactivates():
    s, data = login("patient@keneya.gn")
    assert data.get("reactivated") is True
    u = DB.users.find_one({"_id": ObjectId(S["pid"])})
    assert u["account_status"] == "ACTIVE" and "purge_on" not in u
    r = S["doc"].get(f"{API}/patients/search", params={"name": "Aboubacar"})
    assert any(i["id"] == S["pid"] for i in r.json()["items"])
    _, d2 = login("patient@keneya.gn")
    assert "reactivated" not in d2


# --- Compte Google (TEST_) : suppression, réactivation, purge
def test_google_account_path():
    email = f"test_del96_{uuid.uuid4().hex[:8]}@example.com"
    uid = str(DB.users.insert_one({"email": email, "name": "TEST_Delete Google96", "role": "patient", "google_sub": "TEST_sub_" + uuid.uuid4().hex,
                                   "password_hash": None, "token_version": 0, "account_status": "ACTIVE", "is_test": True,
                                   "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id)
    S.setdefault("test_uids", []).append(uid)
    s = bearer(uid)
    assert s.get(f"{API}/account/deletion").json()["google"] is True
    assert s.post(f"{API}/account/deletion/request", json={"confirm": "SUPPRIMER"}).status_code == 200
    assert s.post(f"{API}/account/deletion/request", json={"confirm": "SUPPRIMER"}).status_code == 429
    DB.users.update_one({"_id": ObjectId(uid)}, {"$set": {"deletion_code.hash": H}})
    assert s.post(f"{API}/account/deletion/confirm", json={"code": "123456"}).status_code == 200
    assert DB.users.find_one({"_id": ObjectId(uid)})["account_status"] == "DELETION_PENDING"
    import account_delete
    from motor.motor_asyncio import AsyncIOMotorClient  # noqa: F401

    async def go():
        u = await account_delete.db.users.find_one({"_id": ObjectId(uid)})
        re = await account_delete.reactivate_if_pending(u)
        await account_delete.db.users.update_one({"_id": ObjectId(uid)}, {"$set": {"account_status": "DELETION_PENDING",
                                                  "purge_on": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
        n = await account_delete.purge_due()
        return re, n
    re, n = asyncio.run(go())
    assert re is True and n >= 1
    assert DB.users.find_one({"_id": ObjectId(uid)}) is None


def test_aggregated_admin_log_no_pii():
    logs = list(DB.admin_audit_logs.find({"action": {"$in": ["account_deletion_requested", "account_reactivated", "account_deleted"]},
                                          "at": {"$gte": S["start"]}}, {"_id": 0}))
    acts = {l["action"] for l in logs}
    assert {"account_deletion_requested", "account_reactivated", "account_deleted"} <= acts
    assert "keneya" not in str(logs) and "Aboubacar" not in str(logs)
