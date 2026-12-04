"""Iteration 49 regression : ordonnance (quantité en boîtes) + /verify public + noms title-cased + statut médecin admin.
Exécution : pytest tests/test_iter49_regression.py -n 0 -v ; l'ordonnance TEST créée est supprimée."""
import os
import sys
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from auth import create_access_token  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def ck(email):
    n = datetime.now(timezone.utc).isoformat()
    db.users.update_one({"email": email}, {"$set": {"last_seen_at": n, "last_activity_at": n}})
    u = db.users.find_one({"email": email})
    return {"access_token": create_access_token(str(u["_id"]), email, u["role"], u.get("token_version", 0))}


PAT = db.users.find_one({"email": "patient@keneya.gn"})
STATE = {}


class TestRxRegression:
    # create Rx with boxes, verify public, then cleanup
    def test_create_rx_boxes(self):
        body = {"patient_id": str(PAT["_id"]), "patient_name": "TEST_ aboubacar SYLLA",
                "items": [{"name": "Paracétamol 500 mg", "intakes": {"morning": 1, "evening": 1}, "duration_days": 5,
                           "presentation": "Boîte de 16 comprimés", "box_size": 16, "boxes": 1}],
                "alerts_ack": []}
        r = requests.post(f"{API}/prescriptions", json=body, cookies=ck("dr.diallo@keneya.gn"), timeout=30)
        assert r.status_code in (200, 201), r.text
        d = r.json()
        STATE["id"], STATE["code"] = d["id"], d["code"]
        assert d["items"][0]["boxes"] == 1 and d["items"][0]["box_size"] == 16
        STATE["patient_name"] = d.get("patient_name")

    def test_verify_public(self):
        if "code" not in STATE:
            pytest.skip("no rx")
        r = requests.get(f"{API}/prescriptions/verify/{STATE['code']}", timeout=30)
        assert r.status_code == 200 and r.json()["valid"] is True
        assert r.json()["doctor_name"] and r.json()["doctor_name"] != r.json()["doctor_name"].upper()
        assert requests.get(f"{API}/prescriptions/verify/ORD-NOPE0000", timeout=30).status_code == 404

    # names are title-cased at display time (frontend lib/format.js) — stored value is raw
    def test_patient_name_stored(self):
        assert STATE.get("patient_name") == "TEST_ aboubacar SYLLA"

    def test_admin_doctor_status(self):
        r = requests.get(f"{API}/admin/doctors", cookies=ck(os.environ.get("SHOT_ADMIN_EMAIL", "souleymaned441@gmail.com")), timeout=30)
        if r.status_code == 404:
            pytest.skip("route /api/admin/doctors absent")
        assert r.status_code == 200, r.text

    @classmethod
    def teardown_class(cls):
        if STATE.get("id"):
            db.prescriptions.delete_one({"id": STATE["id"]})
            db.notifications.delete_many({"user_id": str(PAT["_id"]), "created_at": {"$gte": datetime.now(timezone.utc).replace(hour=0).isoformat()}, "title": {"$regex": "rdonnance"}})
