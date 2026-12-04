# Iteration 106 : retest des drapeaux hidden_block / hidden_sub et validation extend avant step-up. Requiert `python tests/iter105_seed.py setup`.
import sys

import pytest
import requests
from bson import ObjectId

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
A = f"{BASE}/api/admin/accounts"
O = S.load()
db = S.db


def H():
    return {"Authorization": f"Bearer {S.tok(O['admin'])[0]}"}


def step():
    db.users.update_one({"_id": ObjectId(O["admin"])}, {"$set": {"step_up_until": S.iso(S.datetime.now(S.timezone.utc) + S.timedelta(minutes=5))}})


def has_step():
    return "step_up_until" in db.users.find_one({"_id": ObjectId(O["admin"])})


def nm(k):
    return db.users.find_one({"_id": ObjectId(O[k])})["name"]


def vis(k):
    return O[k + "_id"] in {x["id"] for x in requests.get(f"{BASE}/api/doctors", params={"q": "Iter105", "limit": 50}).json()["items"]}


def flags(k):
    return db.doctors.find_one({"id": O[k + "_id"]}, {"_id": 0, "admin_hidden": 1, "hidden_by": 1, "hidden_block": 1, "hidden_sub": 1})


def sub(k, action, **kw):
    step()
    return requests.post(f"{A}/users/{O[k]}/subscription", json={"action": action, "reason": "TEST", "confirm_name": nm(k), **kw}, headers=H())


def blk(k):
    step()
    return requests.post(f"{A}/users/{O[k]}/block", json={"reason": "TEST", "confirm_name": nm(k), "appointments": "keep"}, headers=H())


def unblk(k):
    step()
    return requests.post(f"{A}/users/{O[k]}/unblock", json={"reason": "TEST", "confirm_name": nm(k)}, headers=H())


class TestHideFlags:
    def test_baseline_visible(self):
        assert vis("docB") and vis("docC"), "seed doctors must be listed first"

    def test_suspend_block_unblock_stays_hidden(self):
        assert sub("docB", "suspend").status_code == 200
        assert flags("docB").get("hidden_sub") is True and not vis("docB")
        assert blk("docB").status_code == 200
        assert flags("docB").get("hidden_block") is True
        assert unblk("docB").status_code == 200
        f = flags("docB")
        assert db.subscriptions.find_one({"user_id": O["docB"]})["status"] == "SUSPENDED"
        assert f.get("hidden_sub") is True and "hidden_block" not in f and f.get("admin_hidden") is True, f
        assert not vis("docB")
        assert sub("docB", "reactivate").status_code == 200
        f = flags("docB")
        assert "admin_hidden" not in f and "hidden_sub" not in f, f
        assert vis("docB")

    def test_block_suspend_reactivate_stays_hidden(self):
        assert blk("docC").status_code == 200
        assert sub("docC", "suspend").status_code == 200
        assert sub("docC", "reactivate").status_code == 200
        f = flags("docC")
        assert db.users.find_one({"_id": ObjectId(O["docC"])})["account_status"] == "BLOCKED"
        assert f.get("hidden_block") is True and "hidden_sub" not in f and f.get("admin_hidden") is True, f
        assert not vis("docC")
        assert unblk("docC").status_code == 200
        assert "admin_hidden" not in flags("docC")
        assert vis("docC")


class TestExtendValidation:
    def test_extend_nothing_400_keeps_step_up(self):
        r = sub("docB", "extend", days=0, months=0)
        assert r.status_code == 400 and "jours" in r.json()["detail"]
        assert has_step()

    def test_extend_past_date_400_keeps_step_up(self):
        r = sub("docB", "extend", end_date="2020-01-01")
        assert r.status_code == 400 and "futur" in r.json()["detail"]
        assert has_step()

    def test_extend_valid_consumes_step_up(self):
        r = sub("docB", "extend", days=3)
        assert r.status_code == 200
        assert not has_step()

    def test_extend_invalid_date_format(self):
        r = sub("docB", "extend", end_date="not-a-date")
        assert r.status_code == 400, f"got {r.status_code}: {r.text[:120]}"
