# Iteration 95 : accord en attente (care/shares) + suppression du compte patient (lot 2) : code, désactivation 30 j, réactivation, purge, Google.
# Pré-requis : `cd /app/docs-source && python3 patient_seed.py` (RDV futur démo) ; record_consent posé sur le RDV CONFIRMED à venir.
# Les comptes TEST_ créés sont purgés ; le patient démo est réactivé par connexion à la fin.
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
    S["did"] = DB.doctors.find_one({})["id"]
    yield
    # Sécurité : patient démo toujours réactivé
    if DB.users.find_one({"_id": ObjectId(S["pid"])}).get("account_status") == "DELETION_PENDING":
        login("patient@keneya.gn")
    for e in S.get("test_emails", []):
        DB.users.delete_many({"email": e})


# --- care/shares : accord en attente
def test_shares_pending_with_consent_from():
    items = S["pat"].get(f"{API}/care/shares").json()["items"]
    it = next(i for i in items if i["doctor_id"] == S["did"])
    assert it["level"] == "pending" and it["consent_from"] >= datetime.now().strftime("%Y-%m-%d") and it["revocable"] is True


def test_withdraw_pending_consent():
    r = S["pat"].delete(f"{API}/care/shares/{S['did']}")
    assert r.status_code == 200, r.text
    it = next(i for i in r.json()["items"] if i["doctor_id"] == S["did"])
    assert it["level"] == "limited" and not it["revocable"]
    a = DB.appointments.find_one({"patient_id": S["pid"], "status": "CONFIRMED", "record_consent": {"$exists": True}})
    assert a["record_consent"].get("withdrawn_at")


def test_doctor_forbidden_on_patient_role_endpoint():
    assert S["doc"].get(f"{API}/account/deletion").status_code == 403


# --- suppression du compte : patient démo
def test_deletion_info():
    r = S["pat"].get(f"{API}/account/deletion")
    assert r.status_code == 200
    d = r.json()
    assert d["grace_days"] == 30 and d["email"] == "patient@keneya.gn" and d["google"] is False and d["upcoming"] >= 1
    S["upcoming_ids"] = [a["id"] for a in DB.appointments.find({"patient_id": S["pid"], "status": {"$in": ["PENDING", "CONFIRMED"]},
                                                                  "date": {"$gte": datetime.now(timezone.utc).strftime("%Y-%m-%d")}})]
    S["slot_ids"] = [a["slot_id"] for a in DB.appointments.find({"id": {"$in": S["upcoming_ids"]}}) if a.get("slot_id")]


def test_request_requires_word():
    assert S["pat"].post(f"{API}/account/deletion/request", json={"confirm": "supprimer"}).status_code == 400
    assert S["pat"].post(f"{API}/account/deletion/request", json={"confirm": "OUI"}).status_code == 400


def test_request_stores_hashed_code():
    r = S["pat"].post(f"{API}/account/deletion/request", json={"confirm": "SUPPRIMER"})
    assert r.status_code == 200, r.text
    c = DB.users.find_one({"_id": ObjectId(S["pid"])})["deletion_code"]
    assert len(c["hash"]) == 64 and c["attempts"] == 0
    DB.users.update_one({"_id": ObjectId(S["pid"])}, {"$set": {"deletion_code.hash": H}})


def test_confirm_bad_format_and_wrong_code():
    assert S["pat"].post(f"{API}/account/deletion/confirm", json={"code": "12ab"}).status_code == 422
    r = S["pat"].post(f"{API}/account/deletion/confirm", json={"code": "000000"})
    assert r.status_code == 400
    assert DB.users.find_one({"_id": ObjectId(S["pid"])})["deletion_code"]["attempts"] == 1


def test_confirm_ok_deactivates():
    ver = DB.users.find_one({"_id": ObjectId(S["pid"])}).get("token_version", 0)
    r = S["pat"].post(f"{API}/account/deletion/confirm", json={"code": "123456"})
    assert r.status_code == 200, r.text
    u = DB.users.find_one({"_id": ObjectId(S["pid"])})
    assert u["account_status"] == "DELETION_PENDING" and "deletion_code" not in u
    assert u.get("token_version", 0) == ver + 1
    purge = datetime.fromisoformat(u["purge_on"])
    assert abs((purge - datetime.now(timezone.utc)) - timedelta(days=30)) < timedelta(minutes=5)
    for a in DB.appointments.find({"id": {"$in": S["upcoming_ids"]}}):
        assert a["status"] == "CANCELLED", a["status"]
    for sid in S["slot_ids"]:
        assert DB.slots.find_one({"id": sid})["is_booked"] is False
    assert DB.record_shares.count_documents({"patient_id": S["pid"], "active": True}) == 0
    log = DB.admin_audit_logs.find_one({"action": "account_deletion_requested", "at": {"$gte": S["start"]}})
    assert log and "Aboubacar" not in str(log) and "patient@keneya.gn" not in str(log)


def test_old_session_invalidated():
    assert S["pat"].get(f"{API}/auth/me").status_code == 401


def test_doctor_cannot_open_record():
    r = S["doc"].get(f"{API}/records/{S['pid']}")
    assert r.status_code == 403 and "désactivé" in r.text


def test_patient_hidden_from_doctor_search():
    r = S["doc"].get(f"{API}/patients/search", params={"name": "Aboubacar Sylla", "birth_date": "1990-05-14"})
    if r.status_code == 404:
        pytest.skip("pas d'endpoint /patients/search")
    assert S["pid"] not in r.text


def test_login_reactivates():
    s, data = login("patient@keneya.gn")
    assert data.get("reactivated") is True
    u = DB.users.find_one({"_id": ObjectId(S["pid"])})
    assert u["account_status"] == "ACTIVE" and "purge_on" not in u
    assert DB.admin_audit_logs.find_one({"action": "account_reactivated", "at": {"$gte": S["start"]}})
    _, data2 = login("patient@keneya.gn")
    assert "reactivated" not in data2


# --- compte Google (TEST_) + purge + réinscription
def test_google_patient_delete_purge_and_reregister():
    from auth import hash_password
    email = f"test_del_{uuid.uuid4().hex[:8]}@example.com"
    S.setdefault("test_emails", []).append(email)
    uid = str(DB.users.insert_one({"email": email, "name": "TEST_Delete Google", "role": "patient", "google_sub": "TEST_sub_" + uuid.uuid4().hex,
                                   "password_hash": None, "token_version": 0, "account_status": "ACTIVE", "is_test": True,
                                   "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id)
    s = bearer(uid)
    info = s.get(f"{API}/account/deletion").json()
    assert info["google"] is True
    assert s.post(f"{API}/account/deletion/request", json={"confirm": "SUPPRIMER"}).status_code == 200
    DB.users.update_one({"_id": ObjectId(uid)}, {"$set": {"deletion_code.hash": H}})
    assert s.post(f"{API}/account/deletion/confirm", json={"code": "123456"}).status_code == 200
    assert DB.users.find_one({"_id": ObjectId(uid)})["account_status"] == "DELETION_PENDING"
    DB.users.update_one({"_id": ObjectId(uid)}, {"$set": {"purge_on": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
    import account_delete
    # Réinscription avec le même e-mail (anti-bot neutralisé en process)
    import auth
    from fastapi import BackgroundTasks, Response

    async def ok(*a, **k):
        return None
    auth.verify_turnstile = ok

    class Req:
        client = None
        headers = {}
        cookies = {}
    async def reg():
        return await auth.register(auth.RegisterIn(email=email, password="TEST_Pass123!xyz", name="TEST_Re Inscrit", birth_date="1990-01-01"),
                                   Req(), Response(), BackgroundTasks())
    async def both():
        n = await account_delete.purge_due()
        gone = DB.users.find_one({"email": email}) is None
        return n, gone, await reg()
    n, gone, out = asyncio.run(both())
    assert n >= 1 and gone
    assert DB.admin_audit_logs.find_one({"action": "account_deleted", "at": {"$gte": S["start"]}})
    assert DB.users.find_one({"email": email}), out
