# Iteration 105 : cas limites (suspendu puis bloqué/débloqué ; login e-mail d'un compte bloqué via patient démo, restauré).
import os
import sys

import requests
from bson import ObjectId

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
A = f"{BASE}/api/admin/accounts"
O = S.load()
db = S.db
H = lambda: {"Authorization": f"Bearer {S.tok(O['admin'])[0]}"}  # noqa: E731
step = lambda: db.users.update_one({"_id": ObjectId(O["admin"])}, {"$set": {"step_up_until": S.iso(S.datetime.now(S.timezone.utc) + S.timedelta(minutes=5))}})  # noqa: E731
nm = lambda k: db.users.find_one({"_id": ObjectId(O[k])})["name"]  # noqa: E731
vis = lambda: O["docA_id"] in {x["id"] for x in requests.get(f"{BASE}/api/doctors", params={"q": "Iter105", "limit": 50}).json()["items"]}  # noqa: E731

step(); print("suspend", requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "suspend", "reason": "TEST", "confirm_name": nm("docA")}, headers=H()).status_code)
step(); print("block", requests.post(f"{A}/users/{O['docA']}/block", json={"reason": "TEST", "confirm_name": nm("docA"), "appointments": "keep"}, headers=H()).status_code)
step(); print("unblock", requests.post(f"{A}/users/{O['docA']}/unblock", json={"reason": "TEST", "confirm_name": nm("docA")}, headers=H()).status_code)
print("sub status", db.subscriptions.find_one({"user_id": O["docA"]})["status"], "visible in directory while still SUSPENDED:", vis())
print("doctor doc hidden flags", db.doctors.find_one({"id": O["docA_id"]}, {"_id": 0, "admin_hidden": 1, "hidden_by": 1}))
step(); print("reactivate", requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "reactivate", "reason": "", "confirm_name": nm("docA")}, headers=H()).status_code)
step(); r = requests.post(f"{A}/users/{O['docA']}/subscription", json={"action": "extend", "reason": "TEST", "confirm_name": nm("docA"), "days": 0, "months": 0}, headers=H())
print("extend 0 days ->", r.status_code, r.text[:120])

# Login e-mail compte bloqué (patient démo, restauré ensuite)
pw = [l.split("=", 1)[1].strip().strip('"') for l in open("/app/backend/.env") if l.startswith("SEED_USER_PASSWORD")][0]
p = db.users.find_one({"email": "patient@keneya.gn"})
before = {k: p.get(k) for k in ("account_status", "token_version", "status_before_block", "blocked_reason", "blocked_at")}
sess = requests.Session()
r = sess.post(f"{BASE}/api/auth/login", json={"email": "patient@keneya.gn", "password": pw})
print("demo login before", r.status_code)
try:
    step(); print("block demo", requests.post(f"{A}/users/{p['_id']}/block", json={"reason": "TEST iter105", "confirm_name": p["name"]}, headers=H()).status_code)
    print("existing session /me", sess.get(f"{BASE}/api/auth/me").status_code)
    r = requests.post(f"{BASE}/api/auth/login", json={"email": "patient@keneya.gn", "password": pw})
    print("blocked login", r.status_code, r.json().get("detail"))
    r = requests.post(f"{BASE}/api/auth/login", json={"email": "patient@keneya.gn", "password": "wrongpass123"})
    print("blocked wrong pw", r.status_code, r.json().get("detail"))
finally:
    step(); print("unblock demo", requests.post(f"{A}/users/{p['_id']}/unblock", json={"reason": "TEST iter105", "confirm_name": p["name"]}, headers=H()).status_code)
    db.users.update_one({"_id": p["_id"]}, {"$set": {"account_status": before["account_status"] or "ACTIVE"}, "$unset": {"status_before_block": "", "blocked_reason": "", "blocked_at": ""}})
    db.admin_audit_logs.delete_many({"actor_id": O["admin"], "target_id": str(p["_id"])})
    db.login_attempts.delete_many({"email": "patient@keneya.gn"})
    print("demo restored", db.users.find_one({"_id": p["_id"]}, {"account_status": 1}))
    print("demo login after", requests.post(f"{BASE}/api/auth/login", json={"email": "patient@keneya.gn", "password": pw}).status_code)
