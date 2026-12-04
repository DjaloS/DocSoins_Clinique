# Iteration 105 : admin comptes et abonnements (prolonger, forfait, suspendre, bloquer, supprimer, step-up, audit).
# Prérequis : `python tests/iter105_seed.py setup` ; nettoyage : `python tests/iter105_seed.py clean`.
import os
import sys
import time

import pyotp
import pytest
import requests
from bson import ObjectId

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402

BASE = os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]
BASE = BASE.rstrip("/")
A = f"{BASE}/api/admin/accounts"
O = S.load()
db = S.db


def h(key):
    return {"Authorization": f"Bearer {S.tok(O[key])[0]}"}


def stepup():
    db.users.update_one({"_id": ObjectId(O["admin"])}, {"$set": {"step_up_until": S.iso(S.datetime.now(S.timezone.utc) + S.timedelta(minutes=5))}})


def name(k):
    return db.users.find_one({"_id": ObjectId(O[k])})["name"]


def sub(k):
    return db.subscriptions.find_one({"user_id": O[k]})


def directory_ids():
    r = requests.get(f"{BASE}/api/doctors", params={"limit": 50, "q": "Iter105"})
    d = r.json()
    items = d if isinstance(d, list) else d.get("items") or d.get("doctors") or []
    return {x.get("id") for x in items}


class TestAdminAccounts:
    def test_01_lists_and_filters(self):
        r = requests.get(f"{A}/doctors", headers=h("admin"))
        assert r.status_code == 200
        ids = {x["id"] for x in r.json()["items"]}
        assert {O["docA_id"], O["docB_id"], O["docC_id"]} <= ids
        r = requests.get(f"{A}/doctors", params={"ending": "true"}, headers=h("admin")).json()["items"]
        assert O["docA_id"] in {x["id"] for x in r} and O["docB_id"] not in {x["id"] for x in r}
        r = requests.get(f"{A}/doctors", params={"city": "Kindia", "state": "TRIAL", "plan": "ESSAI"}, headers=h("admin")).json()["items"]
        assert O["docA_id"] in {x["id"] for x in r} and O["docB_id"] not in {x["id"] for x in r}
        r = requests.get(f"{A}/patients", params={"q": "Iter105", "state": "ACTIVE"}, headers=h("admin")).json()["items"]
        assert {x["id"] for x in r} >= {O["pat1"], O["pat2"]}
        assert requests.get(f"{A}/doctors", headers=h("pat1")).status_code == 403

    def test_02_detail(self):
        d = requests.get(f"{A}/users/{O['docA']}", headers=h("admin")).json()
        assert d["state"] == "TRIAL" and d["upcoming_appointments"] == 2 and d["has_medical"] is False
        assert requests.get(f"{A}/users/{O['docB']}", headers=h("admin")).json()["has_medical"] is True

    def test_03_name_and_stepup_required_then_totp(self):
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "extend", "reason": "TEST", "confirm_name": "wrong", "days": 60}, headers=h("admin"))
        assert r.status_code == 400
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "extend", "reason": "", "confirm_name": name("docA"), "days": 60}, headers=h("admin"))
        assert r.status_code == 400
        body = {"action": "extend", "reason": "TEST geste commercial", "confirm_name": name("docA"), "end_date": None, "days": 60}
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json=body, headers=h("admin"))
        assert r.status_code == 403 and "STEP_UP" in r.text, r.text
        r = requests.post(f"{BASE}/api/auth/step-up", json={"code": "000000"}, headers=h("admin"))
        assert r.status_code == 401
        r = requests.post(f"{BASE}/api/auth/step-up", json={"code": pyotp.TOTP(O["secret"]).now()}, headers=h("admin"))
        assert r.status_code == 200, r.text
        old = sub("docA")["expires_at"]
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json=body, headers=h("admin"))
        assert r.status_code == 200, r.text
        new = sub("docA")["expires_at"]
        assert new > old and sub("docA")["status"] == "TRIAL"
        # step-up consommé
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json=body, headers=h("admin"))
        assert r.status_code == 403
        log = db.admin_audit_logs.find_one({"actor_id": O["admin"], "action_type": "SUBSCRIPTION_ADMIN", "target_id": O["docA"]})
        assert log and log["account"] == name("docA") and log["action"] == "extend" and log["reason"] and log["old_value"] and log["new_value"]

    def test_04_bulk_trials_preview_extend(self):
        r = requests.post(f"{A}/trials/preview", json={"days": 90}, headers=h("admin"))
        assert r.status_code == 200
        it = {x["user_id"]: x for x in r.json()["items"]}
        assert O["docB"] in it and O["docC"] in it
        before_b = sub("docB")["expires_at"]
        r = requests.post(f"{A}/trials/extend", json={"days": 90, "reason": "TEST", "confirm_name": "nope"}, headers=h("admin"))
        assert r.status_code == 400
        stepup()
        r = requests.post(f"{A}/trials/extend", json={"days": 90, "reason": "TEST bulk", "confirm_name": "PROLONGER"}, headers=h("admin"))
        assert r.status_code == 200, r.text
        assert sub("docB")["expires_at"] > before_b
        print("bulk updated", r.json()["updated"], "of", len(r.json()["items"]))

    def test_05_activate_without_payment(self):
        stepup()
        r = requests.post(f"{A}/users/{O['docC']}/subscription", json={"action": "activate", "plan": "CABINET", "months": 3, "reason": "TEST espèces", "confirm_name": name("docC")}, headers=h("admin"))
        assert r.status_code == 200, r.text
        s = sub("docC")
        assert s["plan_name"] == "CABINET" and s["status"] == "ACTIVE"
        p = db.subscription_payments.find_one({"user_id": O["docC"], "method": "ADMIN_MANUAL"})
        assert p and p["months"] == 3
        assert db.admin_receipts.find_one({"user_id": O["docC"], "id": p["reference"]})
        d = requests.get(f"{A}/users/{O['docC']}", headers=h("admin")).json()
        assert any(x["method"] == "ADMIN_MANUAL" for x in d["payments"]) and d["state"] == "ACTIVE"
        stepup()
        r = requests.post(f"{A}/users/{O['docC']}/subscription", json={"action": "change", "plan": "CLINIQUE", "reason": "", "confirm_name": name("docC")}, headers=h("admin"))
        assert r.status_code == 200 and sub("docC")["plan_name"] == "CLINIQUE"

    def test_06_suspend_reactivate(self):
        assert O["docA_id"] in directory_ids()
        stepup()
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "suspend", "reason": "TEST impayé", "confirm_name": name("docA")}, headers=h("admin"))
        assert r.status_code == 200, r.text
        assert O["docA_id"] not in directory_ids()
        r = requests.post(f"{BASE}/api/appointments/book", json={"slot_id": O["slots"][2]}, headers=h("pat1"))
        assert r.status_code == 403, r.text
        # le médecin garde la lecture
        r = requests.get(f"{BASE}/api/auth/me", headers=h("docA"))
        assert r.status_code == 200
        r = requests.get(f"{BASE}/api/appointments/doctor", headers=h("docA"))
        print("doctor read during suspension", r.status_code)
        assert r.status_code in (200, 404)
        assert requests.get(f"{A}/users/{O['docA']}", headers=h("admin")).json()["state"] == "SUSPENDED"
        stepup()
        r = requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "reactivate", "reason": "", "confirm_name": name("docA")}, headers=h("admin"))
        assert r.status_code == 200 and sub("docA")["status"] == "TRIAL"
        assert O["docA_id"] in directory_ids()

    def test_07_block_doctor_keep_then_unblock(self):
        stepup()
        r = requests.post(f"{A}/users/{O['docA']}/block", json={"reason": "TEST fraude", "confirm_name": name("docA"), "appointments": "keep"}, headers=h("admin"))
        assert r.status_code == 200 and r.json()["cancelled"] == 0
        assert db.appointments.count_documents({"id": {"$in": O["appts"]}, "status": "CONFIRMED"}) == 2
        assert db.users.find_one({"_id": ObjectId(O["sec"])})["account_status"] == "BLOCKED"
        assert O["docA_id"] not in directory_ids()
        r = requests.get(f"{BASE}/api/auth/me", headers={"Authorization": f"Bearer {self._old_doc_tok}"}) if hasattr(self, "_old_doc_tok") else None
        stepup()
        r = requests.post(f"{A}/users/{O['docA']}/unblock", json={"reason": "TEST", "confirm_name": name("docA")}, headers=h("admin"))
        assert r.status_code == 200
        assert db.users.find_one({"_id": ObjectId(O["sec"])})["account_status"] == "ACTIVE"
        assert O["docA_id"] in directory_ids()

    def test_08_block_doctor_cancel_sessions_invalidated(self):
        old_doc, old_sec = h("docA"), h("sec")
        assert requests.get(f"{BASE}/api/auth/me", headers=old_doc).status_code == 200
        stepup()
        r = requests.post(f"{A}/users/{O['docA']}/block", json={"reason": "TEST fraude", "confirm_name": name("docA"), "appointments": "cancel"}, headers=h("admin"))
        assert r.status_code == 200 and r.json()["cancelled"] == 2, r.text
        assert db.appointments.count_documents({"id": {"$in": O["appts"]}, "status": "CANCELLED"}) == 2
        assert db.notifications.count_documents({"user_id": O["pat1"]}) >= 1
        assert requests.get(f"{BASE}/api/auth/me", headers=old_doc).status_code == 401
        assert requests.get(f"{BASE}/api/auth/me", headers=old_sec).status_code == 401
        r = requests.get(f"{BASE}/api/auth/me", headers=h("docA"))  # nouveau jeton : bloqué
        assert r.status_code == 403 and "bloqué" in r.text
        log = db.admin_audit_logs.find_one({"actor_id": O["admin"], "action_type": "ACCOUNT_BLOCK", "target_id": O["docA"]})
        assert log and log["reason"] == "TEST fraude" and "BLOCKED" in log["new_value"]
        stepup()
        assert requests.post(f"{A}/users/{O['docA']}/unblock", json={"reason": "TEST", "confirm_name": name("docA")}, headers=h("admin")).status_code == 200
        assert db.admin_audit_logs.find_one({"actor_id": O["admin"], "action_type": "ACCOUNT_UNBLOCK"})

    def test_09_block_patient_and_admin_protected(self):
        stepup()
        r = requests.post(f"{A}/users/{O['pat1']}/block", json={"reason": "TEST abus", "confirm_name": name("pat1")}, headers=h("admin"))
        assert r.status_code == 200
        r = requests.get(f"{A}/patients", params={"state": "BLOCKED"}, headers=h("admin")).json()["items"]
        assert O["pat1"] in {x["id"] for x in r}
        assert requests.get(f"{BASE}/api/auth/me", headers=h("pat1")).status_code == 403
        stepup()
        assert requests.post(f"{A}/users/{O['pat1']}/unblock", json={"reason": "TEST", "confirm_name": name("pat1")}, headers=h("admin")).status_code == 200
        stepup()
        r = requests.post(f"{A}/users/{O['admin']}/block", json={"reason": "x", "confirm_name": name("admin")}, headers=h("admin"))
        assert r.status_code == 403
        r = requests.post(f"{A}/users/{O['admin']}/delete", json={"reason": "x", "confirm_name": name("admin")}, headers=h("admin"))
        assert r.status_code == 403

    def test_10_delete_rules(self):
        stepup()
        r = requests.post(f"{A}/users/{O['docB']}/delete", json={"reason": "TEST", "confirm_name": name("docB")}, headers=h("admin"))
        assert r.status_code == 409 and "bloquez-le plutôt" in r.text
        r = requests.post(f"{A}/users/{O['pat2']}/delete", json={"reason": "TEST", "confirm_name": name("pat2")}, headers=h("admin"))
        assert r.status_code == 200 and r.json()["status"] == "DELETION_PENDING", r.text
        assert db.users.find_one({"_id": ObjectId(O["pat2"])})["account_status"] == "DELETION_PENDING"
        r = requests.get(f"{A}/patients", params={"state": "DELETION_PENDING"}, headers=h("admin")).json()["items"]
        assert O["pat2"] in {x["id"] for x in r}
        stepup()
        r = requests.post(f"{A}/users/{O['docC']}/delete", json={"reason": "TEST", "confirm_name": name("docC")}, headers=h("admin"))
        assert r.status_code == 200 and r.json()["status"] == "DELETED"
        assert requests.get(f"{A}/users/{O['docC']}", headers=h("admin")).status_code == 404
        assert db.admin_audit_logs.find_one({"actor_id": O["admin"], "action_type": "ACCOUNT_DELETE"})

    def test_11_end_now(self):
        stepup()
        r = requests.post(f"{A}/users/{O['docB']}/subscription", json={"action": "end", "mode": "now", "reason": "TEST fin", "confirm_name": name("docB")}, headers=h("admin"))
        assert r.status_code == 200 and sub("docB")["status"] == "EXPIRED"
        assert requests.get(f"{A}/users/{O['docB']}", headers=h("admin")).json()["state"] == "EXPIRED"
