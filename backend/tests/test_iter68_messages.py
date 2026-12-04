# Iteration 68 – Part F messaging doctor <-> secretariat + Part D (unread flag) + report rx_auto flag.
# Uses permanent TEST- accounts. Run with -n 0. Cleans only data created here (messages, notifications, appts, rx, reports).
import os
import sys
import time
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
ACC = TA.setup()
U = {r: DB.users.find_one({"email": TA.ACCOUNTS[r][0]}) for r in ("doctor", "doctor2", "secretary", "patient")}
DOC, SEC, DOC2 = (str(U[r]["_id"]) for r in ("doctor", "secretary", "doctor2"))
PAIR = ":".join(sorted([DOC, SEC]))
ST = {"msgs": [], "appts": [], "rx": [], "reports": [], "t0": datetime.now(timezone.utc).isoformat()}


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
    DB.prescriptions.delete_many({"client_ref": {"$in": ST["rx"]}})
    DB.medical_reports.delete_many({"id": {"$in": ST["reports"]}})


def post(s, **body):
    r = s.post(f"{BASE_URL}/api/messages", json=body)
    if r.status_code == 200:
        ST["msgs"].append(r.json()["id"])
    return r


# Unread endpoint: enabled for TEST doctor + secretary, disabled for doctor2 (no option)
def test_01_unread_flags():
    for role, en in (("doctor", True), ("secretary", True), ("doctor2", False)):
        r = sess(role).get(f"{BASE_URL}/api/messages/unread")
        assert r.status_code == 200, r.text
        assert r.json()["enabled"] is en, (role, r.json())


# Conversations: cabinet group + 1-to-1, quick replies
def test_02_conversations():
    d = sess("doctor").get(f"{BASE_URL}/api/messages/conversations").json()
    ids = [c["id"] for c in d["items"]]
    assert "cabinet" in ids and PAIR in ids, ids
    assert d["quick_replies"] == ["Patient suivant", "Le patient est arrivé", "Merci de rappeler le patient", "Pause 10 min"]
    s = sess("secretary").get(f"{BASE_URL}/api/messages/conversations").json()
    assert PAIR in [c["id"] for c in s["items"]]


# Send text -> recipient unread +1, notification inserted, read receipt after recipient opens thread
def test_03_send_read_receipt_notification():
    doc, sec = sess("doctor"), sess("secretary")
    before = sec.get(f"{BASE_URL}/api/messages/unread").json()["count"]
    r = post(doc, conv_id=PAIR, text="TEST_68 bonjour")
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["mine"] is True and m["read"] is False and m["text"] == "TEST_68 bonjour"
    assert sec.get(f"{BASE_URL}/api/messages/unread").json()["count"] == before + 1
    assert DB.notifications.find_one({"user_id": SEC, "kind": "message", "created_at": m["created_at"]})
    t = doc.get(f"{BASE_URL}/api/messages/{PAIR}").json()["items"]
    assert next(x for x in t if x["id"] == m["id"])["read"] is False
    t2 = sec.get(f"{BASE_URL}/api/messages/{PAIR}").json()["items"]
    assert next(x for x in t2 if x["id"] == m["id"])["mine"] is False
    assert sec.get(f"{BASE_URL}/api/messages/unread").json()["count"] == before
    t3 = doc.get(f"{BASE_URL}/api/messages/{PAIR}").json()["items"]
    assert next(x for x in t3 if x["id"] == m["id"])["read"] is True


# Cabinet group message + empty message 422 + unknown conv 403
def test_04_cabinet_and_validation():
    sec = sess("secretary")
    r = post(sec, conv_id="cabinet", text="Le patient est arrivé")
    assert r.status_code == 200
    assert DB.notifications.find_one({"user_id": DOC, "kind": "message", "created_at": r.json()["created_at"]})
    assert post(sec, conv_id="cabinet", text="   ").status_code == 422
    assert post(sec, conv_id=f"{SEC}:{DOC2}", text="x").status_code == 403
    assert post(sec, conv_id="cabinet", text="x" * 1001).status_code == 422


# Patient card: abbreviated name, time, status; no medical content; other doctor's appt -> 404
def test_05_patient_card():
    aid = f"test68-appt-{uuid.uuid4().hex[:8]}"
    ST["appts"].append(aid)
    DB.appointments.insert_one({"id": aid, "doctor_id": "TEST-doctor", "patient_id": ACC["patient"]["uid"], "patient_name": "TEST-Patient Durand Mamadou",
                                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "start_time": "10:30", "end_time": "10:45", "status": "ARRIVED",
                                "is_test": True, "reason": "TEST secret medical", "created_at": datetime.now(timezone.utc).isoformat()})
    r = post(sess("secretary"), conv_id="cabinet", patient_card={"appointment_id": aid})
    assert r.status_code == 200, r.text
    c = r.json()["patient_card"]
    assert c["name"] == "TEST-Patient D." and c["time"] == "10:30" and c["status"] == "ARRIVED"
    assert set(c) == {"appointment_id", "patient_id", "name", "time", "status"}
    assert "secret" not in str(r.json())
    assert post(sess("secretary"), conv_id="cabinet", patient_card={"appointment_id": "nope"}).status_code == 404


# Access control: doctor2 (other cabinet, no option) gets 403 everywhere
def test_06_doctor2_forbidden():
    d2 = sess("doctor2")
    assert d2.get(f"{BASE_URL}/api/messages/conversations").status_code == 403
    assert d2.get(f"{BASE_URL}/api/messages/{PAIR}").status_code == 403
    assert d2.get(f"{BASE_URL}/api/messages/cabinet").status_code == 403
    assert post(d2, conv_id=PAIR, text="intrus").status_code == 403


# doctor2 with secretariat option temporarily enabled still cannot read TEST doctor's threads
def test_07_doctor2_with_option_isolated():
    prev = DB.secretariat_options.find_one({"owner_id": DOC2})
    DB.secretariat_options.update_one({"owner_id": DOC2}, {"$set": {"enabled": True}}, upsert=True)
    try:
        d2 = sess("doctor2")
        c = d2.get(f"{BASE_URL}/api/messages/cabinet")
        if c.status_code == 200:  # own (empty) cabinet only
            assert all(m["owner_id"] == DOC2 for m in c.json()["items"])
        assert d2.get(f"{BASE_URL}/api/messages/{PAIR}").status_code == 403
        assert post(d2, conv_id=PAIR, text="intrus").status_code == 403
    finally:
        if prev:
            DB.secretariat_options.replace_one({"owner_id": DOC2}, prev)
        else:
            DB.secretariat_options.delete_one({"owner_id": DOC2})


# Suspended secretary (team_suspended_at, then account_status SUSPENDED) -> 403, restored afterwards
@pytest.mark.parametrize("field,val", [("team_suspended_at", "2026-01-01T00:00:00+00:00"), ("account_status", "SUSPENDED")])
def test_08_suspended_secretary(field, val):
    orig = DB.users.find_one({"_id": U["secretary"]["_id"]})
    DB.users.update_one({"_id": U["secretary"]["_id"]}, {"$set": {field: val}})
    try:
        s = sess("secretary")
        r = s.get(f"{BASE_URL}/api/messages/conversations")
        assert r.status_code in (401, 403), r.status_code
        assert post(s, conv_id="cabinet", text="x").status_code in (401, 403)
        assert sess("doctor").get(f"{BASE_URL}/api/messages/conversations").status_code == 200
        assert PAIR not in [c["id"] for c in sess("doctor").get(f"{BASE_URL}/api/messages/conversations").json()["items"]]
    finally:
        if field in orig:
            DB.users.update_one({"_id": orig["_id"]}, {"$set": {field: orig[field]}})
        else:
            DB.users.update_one({"_id": orig["_id"]}, {"$unset": {field: ""}})
    assert sess("secretary").get(f"{BASE_URL}/api/messages/conversations").status_code == 200


# Patient role cannot use messaging
def test_09_patient_forbidden():
    assert sess("patient").get(f"{BASE_URL}/api/messages/conversations").status_code == 403


# Cron: 401 without secret; with secret marks old unread message emailed and logs e-mail
def test_10_cron_unread():
    assert requests.post(f"{BASE_URL}/api/cron/unread-messages").status_code == 401
    mid = str(uuid.uuid4())
    ST["msgs"].append(mid)
    old = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
    DB.messages.insert_one({"id": mid, "owner_id": DOC, "conv_id": PAIR, "from_id": SEC, "from_name": "TEST", "text": "TEST_68 old",
                            "patient_card": None, "read_by": [], "emailed": False, "created_at": old})
    t = datetime.now(timezone.utc).isoformat()
    r = requests.post(f"{BASE_URL}/api/cron/unread-messages", headers={"Authorization": f"Bearer {os.environ['WEBHOOK_CRON_SECRET']}"})
    assert r.status_code == 200
    for _ in range(10):
        time.sleep(1)
        if DB.messages.find_one({"id": mid})["emailed"]:
            break
    assert DB.messages.find_one({"id": mid})["emailed"] is True
    assert DB.email_log.find_one({"kind": "message", "at": {"$gte": t}})


# Report rx_auto flag: prescription signed BEFORE draft -> rx_auto true in response
def test_11_report_rx_auto_flag():
    doc = sess("doctor")
    pid = ACC["patient"]["uid"]
    share = not DB.record_shares.find_one({"patient_id": pid, "doctor_id": "TEST-doctor", "active": True})
    if share:
        DB.record_shares.insert_one({"patient_id": pid, "doctor_id": "TEST-doctor", "active": True, "basis": "share", "is_test": True, "t68": True})
    try:
        cref = uuid.uuid4().hex
        ST["rx"].append(cref)
        item = {"name": "TEST_68 Doliprane", "off_catalog": True, "unit": "cp", "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 5}
        assert doc.post(f"{BASE_URL}/api/prescriptions", json={"patient_id": pid, "patient_name": "TEST-Patient", "items": [item], "client_ref": cref}).status_code == 200
        r = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": pid, "kind": "compte_rendu", "use_ai": False, "motif": "TEST68", "rx_client_refs": [cref], "consult_ref": uuid.uuid4().hex})
        assert r.status_code == 200, r.text
        ST["reports"].append(r.json()["id"])
        assert r.json().get("rx_auto") is True
        g = doc.get(f"{BASE_URL}/api/reports/{r.json()['id']}")
        if g.status_code == 200:
            assert g.json().get("rx_auto") is True
        r2 = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": pid, "kind": "compte_rendu", "use_ai": False, "motif": "TEST68b", "consult_ref": uuid.uuid4().hex})
        ST["reports"].append(r2.json()["id"])
        assert r2.json().get("rx_auto") is False
    finally:
        if share:
            DB.record_shares.delete_many({"t68": True})
