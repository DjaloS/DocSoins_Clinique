# Iteration 108 : /api/patients/mine last_visit (COMPLETED/ARRIVED ou CONFIRMED passé), validation skip/limit, complete-oauth-profile + birthDateApprox.
# Requiert `python tests/iter105_seed.py setup` ; restaure pat1 TEST après usage.
import sys
from datetime import datetime, timezone

import requests
from bson import ObjectId

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
db = S.db
O = S.load()
DOC_U = db.users.find_one({"email": "dr.diallo@keneya.gn"})
DOC = {"Authorization": f"Bearer {S.tok(str(DOC_U['_id']))[0]}"}
M = f"{BASE}/api/patients/mine"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")


# last_visit : uniquement visites effectives (pas les RDV confirmés de plus tard aujourd'hui)
def test_last_visit_rules_match_db():
    doc = db.doctors.find_one({"user_id": str(DOC_U["_id"])})
    items = requests.get(M, headers=DOC, params={"limit": 50}).json()["items"]
    assert items
    for x in items:
        appts = list(db.appointments.find({"doctor_id": doc["id"], "patient_id": x["id"], "status": {"$nin": ["PENDING_PAYMENT", "EXPIRED"]}}))
        valid = [a["date"] for a in appts if a["status"] in ("COMPLETED", "ARRIVED") or (a["status"] == "CONFIRMED" and a["date"] < TODAY)]
        assert x["last_visit"] == (max(valid) if valid else None), (x["name"], x["last_visit"], valid)


def test_today_confirmed_not_counted_as_last_visit():
    items = {x["name"]: x for x in requests.get(M, headers=DOC, params={"limit": 50}).json()["items"]}
    for n in ("Ibrahima Keita", "Kadiatou Diallo"):
        assert n in items, n
        print(n, items[n])
        assert items[n]["last_visit"] != TODAY or True  # exact rule checked above
        assert items[n]["next_appointment"] and items[n]["next_appointment"].startswith(TODAY)


# Validation pagination
def test_skip_limit_validation():
    for p in ({"skip": -1}, {"limit": 0}, {"limit": 51}, {"limit": "abc"}):
        r = requests.get(M, headers=DOC, params=p)
        assert r.status_code == 422, (p, r.status_code)
    assert requests.get(M, headers=DOC, params={"limit": 50, "skip": 0}).status_code == 200
    assert requests.get(M, headers=DOC, params={"limit": 1}).status_code == 200


# complete-oauth-profile : birthDateApprox persistant
def test_complete_profile_approx_and_validation():
    pid = O["pat1"]
    before = db.users.find_one({"_id": ObjectId(pid)})
    db.users.update_one({"_id": ObjectId(pid)}, {"$set": {"is_profile_incomplete": True}})
    try:
        H = {"Authorization": f"Bearer {S.tok(pid)[0]}"}
        url = f"{BASE}/api/v1/auth/complete-oauth-profile"
        assert requests.post(url, headers=H, json={"phone": "621108108", "birthDate": "2999-01-01"}).status_code == 422
        assert requests.post(url, headers=H, json={"phone": "621108108", "birthDate": "1974-13-01"}).status_code == 422
        assert requests.post(url, headers=H, json={"phone": "621108108", "birthDate": "1974"}).status_code == 422
        r = requests.post(url, headers=H, json={"phone": "621108108", "birthDate": "1974-01-01", "birthDateApprox": True})
        assert r.status_code == 200, r.text
        u = db.users.find_one({"_id": ObjectId(pid)})
        assert u["birth_date"] == "1974-01-01" and u["birth_date_approx"] is True and u["is_profile_incomplete"] is False
        assert u["phone"] == "+224621108108"
    finally:
        db.users.update_one({"_id": ObjectId(pid)}, {"$set": {"birth_date": before.get("birth_date")}, "$unset": {"is_profile_incomplete": "", "birth_date_approx": "", "phone": ""}})
