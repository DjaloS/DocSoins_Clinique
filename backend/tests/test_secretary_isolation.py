"""Vérifie côté API que le compte secrétaire n'accède à aucune donnée clinique.
Lancer : cd /app/backend && python -m pytest tests/test_secretary_isolation.py -q -s
"""
import os

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def _headers(email):
    u = db.users.find_one({"email": email})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), email, u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def ctx():
    sec = db.users.find_one({"email": "secretariat@keneya.gn"})
    had_mfa = sec.get("mfa_enabled")
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": True}})  # simule une session MFA validée
    pid = str(db.users.find_one({"email": "patient@keneya.gn"})["_id"])
    yield _headers("secretariat@keneya.gn"), pid
    db.users.update_one({"_id": sec["_id"]}, {"$set": {"mfa_enabled": had_mfa}} if had_mfa is not None else {"$unset": {"mfa_enabled": ""}})


BLOCKED = [
    ("GET", "/records/{pid}", None),
    ("PUT", "/records", {"patient_id": "{pid}"}),
    ("POST", "/records/note", {"patient_id": "{pid}", "note": "test"}),
    ("GET", "/prescriptions/patient/{pid}", None),
    ("POST", "/prescriptions", {"patient_id": "{pid}", "patient_name": "x", "items": []}),
]


@pytest.mark.parametrize("method,path,body", BLOCKED)
def test_secretary_blocked(ctx, method, path, body):
    h, pid = ctx
    js = {k: (v.replace("{pid}", pid) if isinstance(v, str) else v) for k, v in body.items()} if body else None
    r = requests.request(method, API + path.replace("{pid}", pid), headers=h, json=js)
    print(f"{method} {path} -> {r.status_code}")
    assert r.status_code == 403


def test_secretary_keeps_agenda_and_cash(ctx):
    h, _ = ctx
    for path in ("/appointments/doctor", "/billing/journals"):
        r = requests.get(API + path, headers=h)
        print(f"GET {path} -> {r.status_code}")
        assert r.status_code == 200
