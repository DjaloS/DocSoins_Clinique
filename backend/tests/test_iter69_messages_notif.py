# Iteration 69 – messaging fixes: thread open marks message notifications read, secretary notif link,
# conversation unread reset, patient card on today's appointment (secretary side). Run with -n 0.
import os
import sys
import uuid
from datetime import datetime, timezone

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
TA.setup()
U = {r: DB.users.find_one({"email": TA.ACCOUNTS[r][0]}) for r in ("doctor", "secretary", "patient")}
DOC, SEC = str(U["doctor"]["_id"]), str(U["secretary"]["_id"])
PAIR = ":".join(sorted([DOC, SEC]))
ST = {"msgs": [], "appts": [], "t0": datetime.now(timezone.utc).isoformat()}


def sess(role):
    u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    DB.messages.delete_many({"id": {"$in": ST["msgs"]}})
    DB.notifications.delete_many({"kind": "message", "user_id": {"$in": [DOC, SEC]}, "created_at": {"$gte": ST["t0"]}})
    DB.appointments.delete_many({"id": {"$in": ST["appts"]}})


def post(s, **body):
    r = s.post(f"{BASE_URL}/api/messages", json=body)
    if r.status_code == 200:
        ST["msgs"].append(r.json()["id"])
    return r


def conv(s, cid):
    return next(c for c in s.get(f"{BASE_URL}/api/messages/conversations").json()["items"] if c["id"] == cid)


# Doctor -> secretary: notification link points to /caisse?tab=messages; opening thread marks notif read + unread 0
def test_01_secretary_link_and_read_on_open():
    doc, sec = sess("doctor"), sess("secretary")
    m = post(doc, conv_id=PAIR, text="TEST_69 a").json()
    post(doc, conv_id=PAIR, text="TEST_69 b")
    n = DB.notifications.find_one({"user_id": SEC, "kind": "message", "created_at": m["created_at"]})
    assert n and n["link"] == "/caisse?tab=messages" and n["conv_id"] == PAIR and n["read"] is False
    assert conv(sec, PAIR)["unread"] >= 2
    assert sec.get(f"{BASE_URL}/api/messages/{PAIR}").status_code == 200
    assert conv(sec, PAIR)["unread"] == 0
    assert DB.notifications.count_documents({"user_id": SEC, "kind": "message", "conv_id": PAIR, "read": False}) == 0


# Secretary -> doctor in cabinet group: doctor link /medecin?v=messages; opening other conv does NOT mark it read
def test_02_doctor_link_and_isolation():
    doc, sec = sess("doctor"), sess("secretary")
    m = post(sec, conv_id="cabinet", text="TEST_69 group").json()
    n = DB.notifications.find_one({"user_id": DOC, "kind": "message", "created_at": m["created_at"]})
    assert n and n["link"] == "/medecin?v=messages" and n["conv_id"] == "cabinet"
    doc.get(f"{BASE_URL}/api/messages/{PAIR}")
    assert DB.notifications.find_one({"id": n["id"]})["read"] is False
    doc.get(f"{BASE_URL}/api/messages/cabinet")
    assert DB.notifications.find_one({"id": n["id"]})["read"] is True
    assert conv(doc, "cabinet")["unread"] == 0


# Secretary sends a patient card for a today's appointment of the clinic doctor
def test_03_secretary_patient_card_today():
    did = DB.doctors.find_one({"user_id": DOC})["id"]
    aid = f"TEST_69-{uuid.uuid4()}"
    today = datetime.now(timezone.utc).date().isoformat()
    DB.appointments.insert_one({"id": aid, "doctor_id": did, "patient_id": str(U["patient"]["_id"]), "patient_name": "TEST Patient Card",
                                "date": today, "start_time": "23:50", "end_time": "23:59", "status": "CONFIRMED", "fee_gnf": 1000,
                                "created_at": datetime.now(timezone.utc).isoformat()})
    ST["appts"].append(aid)
    sec = sess("secretary")
    lst = sec.get(f"{BASE_URL}/api/appointments/doctor", params={"doctor_id": did, "date": today}).json()["items"]
    assert aid in [a["id"] for a in lst]
    r = post(sec, conv_id=PAIR, text="", patient_card={"appointment_id": aid})
    assert r.status_code == 200, r.text
    c = r.json()["patient_card"]
    assert c["appointment_id"] == aid and c["name"] == "TEST P." and c["time"] == "23:50"
