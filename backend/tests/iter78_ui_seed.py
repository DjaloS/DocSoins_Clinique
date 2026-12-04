# Iteration 78 UI helper: temporarily make TEST-doctor public with an APPROVED secondary 'Pédiatre' (setup) / restore (restore).
import json
import os
import sys

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402

DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
F = "/tmp/iter78_ui_orig.json"


def bust():
    u = DB.users.find_one({"role": "admin"})
    s = requests.Session()
    s.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    c = DB.clinics.find_one({"name": "Centre Médical de Kaloum"})
    # approve/remove call resets cache; use a harmless 404 path is not enough, so use the secondary endpoint
    return s


if sys.argv[1] == "setup":
    d = DB.doctors.find_one({"id": "TEST-doctor"}, {"_id": 0, "is_test": 1, "schedule": 1, "secondary_specialties": 1, "secondary_review": 1})
    json.dump(d, open(F, "w"))
    DB.doctors.update_one({"id": "TEST-doctor"}, {"$unset": {"is_test": ""}, "$set": {
        "schedule": {"duration": 30, "days": {str(i): [["09:00", "16:00"]] for i in range(6)}, "closed_dates": []},
        "secondary_specialties": ["Pédiatre"], "secondary_review": {"Pédiatre": "PENDING"}}})
    r = bust().put(f"{BASE}/api/search/admin/doctors/TEST-doctor/secondary", json={"specialty": "Pédiatre", "action": "approve"})
    print("approve", r.status_code)
else:
    o = json.load(open(F))
    s = bust()
    r = s.put(f"{BASE}/api/search/admin/doctors/TEST-doctor/secondary", json={"specialty": "Pédiatre", "action": "remove"})
    print("remove", r.status_code)
    st = {k: o[k] for k in ("is_test", "schedule", "secondary_specialties", "secondary_review") if k in o}
    un = {k: "" for k in ("is_test", "schedule") if k not in o}
    DB.doctors.update_one({"id": "TEST-doctor"}, {"$set": st, **({"$unset": un} if un else {})})
    print(DB.doctors.find_one({"id": "TEST-doctor"}, {"_id": 0, "is_test": 1, "schedule": 1, "secondary_specialties": 1, "secondary_review": 1}))
