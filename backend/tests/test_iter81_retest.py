# Iteration 81 – retest of iter80 fixes: deliveries._documents scoped to THIS consultation (rx by appointment_id / rx_client_refs + superseded_by,
# reports by consult_ref), portal notification dedupe, send/resend regression. Requires `python tests/iter81_seed.py setup`. Run with -n 0.
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402
import test_accounts as TA  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ST = json.load(open("/tmp/iter75_state.json"))
PID = str(DB.users.find_one({"email": TA.ACCOUNTS["patient"][0]})["_id"])
DUID = DB.doctors.find_one({"id": "TEST-doctor"})["user_id"]
NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")


def sess(role):
    u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


def opts(aid, role="doctor"):
    r = sess(role).get(f"{BASE_URL}/api/deliveries/appointment/{aid}")
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def extra():
    """Second consultation today (own rx v1->v2 via rx_client_refs + own report) and an old consultation (no docs)."""
    tag = uuid.uuid4().hex[:6]
    a2, old = f"TEST_iter81_{tag}_a2", f"TEST_iter81_{tag}_old"
    base = {"doctor_id": "TEST-doctor", "doctor_name": "Dr TEST", "patient_id": PID, "patient_name": "TEST", "mode": "IN_PERSON",
            "status": "COMPLETED", "completed_at": NOW.isoformat(), "created_at": NOW.isoformat()}
    DB.appointments.insert_many([{**base, "id": a2, "date": TODAY, "start_time": "11:00"},
                                 {**base, "id": old, "date": (NOW - timedelta(days=60)).strftime("%Y-%m-%d"), "start_time": "09:00"}])
    cref, rxref = f"TEST_c_{tag}", f"TEST_rx_{tag}"
    rx1, rx2 = f"TEST_rx1_{tag}", f"TEST_rx2_{tag}"
    t1, t2 = (NOW + timedelta(seconds=5)).isoformat(), (NOW + timedelta(seconds=10)).isoformat()
    DB.prescriptions.insert_many([
        {"id": rx1, "patient_id": PID, "doctor_id": DUID, "status": "SIGNED", "code": "ORD-TEST81V1", "version": 1, "client_ref": rxref, "superseded_by": rx2, "created_at": t1},
        {"id": rx2, "patient_id": PID, "doctor_id": DUID, "status": "SIGNED", "code": "ORD-TEST81V2", "version": 2, "client_ref": f"{rxref}_v2", "created_at": t2}])
    rep = f"TEST_rep_{tag}"
    DB.medical_reports.insert_one({"id": rep, "patient_id": PID, "doctor_user_id": DUID, "kind": "compte_rendu", "consult_ref": cref,
                                   "versions": [{"version": 1}, {"version": 2}], "created_at": t2})
    cid = f"TEST_cons_{tag}"
    DB.consultations.insert_one({"id": cid, "appointment_id": a2, "client_ref": cref, "rx_client_refs": [rxref], "patient_id": PID, "version": 1})
    yield {"a2": a2, "old": old, "rx1": rx1, "rx2": rx2, "rep": rep}
    DB.appointments.delete_many({"id": {"$in": [a2, old]}})
    DB.prescriptions.delete_many({"id": {"$in": [rx1, rx2]}})
    DB.medical_reports.delete_one({"id": rep})
    DB.consultations.delete_one({"id": cid})
    DB.deliveries.delete_many({"appointment_id": {"$in": [a2, old]}})


# --- FIX 2: documents scoped to the consultation
class TestDocumentsScope:
    def test_0830_has_own_docs(self, extra):
        d = opts(ST["done"])
        types = {x["type"]: x for x in d["documents"]}
        assert {"rx", "report", "receipt"} <= set(types), d["documents"]
        assert types["rx"]["id"] not in (extra["rx1"], extra["rx2"])
        assert types["report"]["id"] == ST["reports"][0]

    @pytest.mark.parametrize("key", ["late", "offline"])
    def test_1000_1030_no_docs(self, key, extra):
        d = opts(ST[key])
        assert d["documents"] == [], d["documents"]

    def test_old_consult_no_docs(self, extra):
        assert opts(extra["old"])["documents"] == []

    def test_second_consult_own_latest_rx_and_report(self, extra):
        d = opts(extra["a2"])
        types = {x["type"]: x for x in d["documents"]}
        assert set(types) == {"rx", "report"}, d["documents"]
        assert types["rx"]["id"] == extra["rx2"] and "v2" in types["rx"]["label"] and "ORD-TEST81V2" in types["rx"]["card"]
        assert types["report"]["id"] == extra["rep"] and "v2" in types["report"]["label"]

    def test_send_foreign_doc_rejected(self, extra):
        r = sess("doctor").post(f"{BASE_URL}/api/deliveries/appointment/{ST['late']}", json={"documents": [ST["reports"][0]], "channels": ["portal"]})
        assert r.status_code == 403, r.text

    def test_secretary_only_receipt(self):
        assert [x["type"] for x in opts(ST["done"], "secretary")["documents"]] == ["receipt"]


# --- FIX 3: portal notification dedupe + send/resend regression
class TestNotifDedupe:
    def test_send_twice_one_unread(self):
        s = sess("doctor")
        docs = [x["id"] for x in opts(ST["done"])["documents"]]
        r1 = s.post(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}", json={"documents": docs, "channels": ["portal"]})
        assert r1.status_code == 200, r1.text
        n1 = list(DB.notifications.find({"user_id": PID, "title": "Nouveau document disponible", "read": False}))
        r2 = s.post(f"{BASE_URL}/api/deliveries/appointment/{ST['done']}", json={"documents": docs, "channels": ["portal"]})
        assert r2.status_code == 200, r2.text
        n2 = list(DB.notifications.find({"user_id": PID, "title": "Nouveau document disponible", "read": False}))
        assert len(n2) == len(n1), (len(n1), len(n2))
        same = [n for n in n2 if n["id"] in {m["id"] for m in n1}]
        assert max(n["created_at"] for n in same) >= max(n["created_at"] for n in n1)
        bodies = [n["body"] for n in n2]
        assert len(bodies) == len(set(bodies)), "duplicate unread bodies"
        h = opts(ST["done"])["history"]
        assert len(h) >= 2 and h[0]["id"] == r2.json()["id"]

    def test_resend(self):
        h = opts(ST["done"])["history"]
        r = sess("doctor").post(f"{BASE_URL}/api/deliveries/{h[0]['id']}/resend")
        assert r.status_code == 200, r.text
        assert r.json()["resent_of"] == h[0]["id"]
        n = DB.notifications.count_documents({"user_id": PID, "title": "Nouveau document disponible", "read": False, "body": DB.notifications.find_one({"user_id": PID, "title": "Nouveau document disponible", "read": False}, sort=[("created_at", -1)])["body"]})
        assert n == 1
