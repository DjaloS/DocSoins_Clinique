# Iteration 97 : verrou mfa/confirm + mfa/disable, jour J (live), retard cabinet, « j'aurai du retard », liste d'attente.
# Pré-requis : `python tests/iter97_live_seed.py setup` (état dans /tmp/iter97_state.json). Lancer avec -n 0.
import json
import os
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import pyotp
import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
import auth  # noqa: E402

BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = f"{BASE_URL}/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ST = json.load(open("/tmp/iter97_state.json"))
DOC = "1ddd8cec-79be-48e0-9975-7124ce827637"
UIDS = []


def sess(key):
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + ST["tok"][key]
    return s


def mk_user():
    email = f"test_iter97_{uuid.uuid4().hex[:6]}@example.com"
    uid = str(DB.users.insert_one({"email": email, "name": "TEST_iter97 MFA", "role": "patient", "is_test": True, "account_status": "ACTIVE",
                                   "password_hash": auth.hash_password("TEST_Pass123!xyz"), "token_version": 0, "birth_date": "1990-01-01",
                                   "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id)
    UIDS.append(uid)
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + auth.create_access_token(uid, email, "patient", 0)
    return uid, s


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for uid in UIDS:
        DB.users.delete_one({"_id": ObjectId(uid)})
        DB.mfa_challenges.delete_many({"user_id": uid})
        DB.trusted_devices.delete_many({"user_id": uid})


# --- P1.4 mfa/confirm : 5 codes faux -> 429, puis même un bon code -> 429
def test_mfa_confirm_lock():
    uid, s = mk_user()
    secret = s.post(f"{API}/auth/mfa/setup").json()["secret"]
    good = pyotp.TOTP(secret).now()
    bad = "000000" if good != "000000" else "111111"
    codes = [s.post(f"{API}/auth/mfa/confirm", json={"code": bad}).status_code for _ in range(5)]
    print("confirm codes", codes)
    assert codes[:4] == [400] * 4 and codes[4] == 429
    r = s.post(f"{API}/auth/mfa/confirm", json={"code": pyotp.TOTP(secret).now()})
    assert r.status_code == 429 and "15 minutes" in r.json()["detail"]
    u = DB.users.find_one({"_id": ObjectId(uid)})
    assert u.get("mfa_confirm_lock") and not u.get("mfa_enabled")


# --- P1.6 mfa/disable mot de passe faux 5 fois -> 429
def test_mfa_disable_lock():
    uid, s = mk_user()
    secret = s.post(f"{API}/auth/mfa/setup").json()["secret"]
    assert s.post(f"{API}/auth/mfa/confirm", json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    codes = [s.post(f"{API}/auth/mfa/disable", json={"password": "wrongpass"}).status_code for _ in range(6)]
    print("disable codes", codes)
    assert 429 in codes[4:6]
    assert s.post(f"{API}/auth/mfa/disable", json={"password": "TEST_Pass123!xyz"}).status_code == 429


# --- P2.A live patient
def test_live_patient():
    r = sess("demo").get(f"{API}/live/appointment/{ST['appts']['demo']}")
    assert r.status_code == 200, r.text
    d = r.json()
    print("live demo", d)
    assert d["live"] is True and d["ahead"] == 2 and d["delay_min"] == 0 and d["my_late_min"] == 0
    assert set(d) == {"live", "ahead", "estimate", "delay_min", "updated_at", "my_late_min"}
    assert "TEST_" not in r.text
    d2 = sess("p2").get(f"{API}/live/appointment/{ST['appts']['p2']}").json()
    assert d2["ahead"] == 3
    # autre patient -> 404
    assert sess("p2").get(f"{API}/live/appointment/{ST['appts']['demo']}").status_code == 404
    assert sess("doctor").get(f"{API}/live/appointment/{ST['appts']['demo']}").status_code == 403


def test_patient_late():
    s = sess("demo")
    assert s.post(f"{API}/live/appointment/{ST['appts']['demo']}/late", json={"minutes": 15}).status_code == 400
    r = s.post(f"{API}/live/appointment/{ST['appts']['demo']}/late", json={"minutes": 20})
    assert r.status_code == 200 and r.json()["my_late_min"] == 20
    assert s.get(f"{API}/live/appointment/{ST['appts']['demo']}").json()["my_late_min"] == 20
    a = DB.appointments.find_one({"id": ST["appts"]["demo"]})
    assert a["patient_late_min"] == 20
    time.sleep(2)
    doc_uid = str(DB.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"])
    n = DB.notifications.find_one({"user_id": doc_uid, "title": "Patient en retard", "created_at": {"$gte": ST["start"]}})
    print("late notif", n and n["body"])
    assert n
    # walk-in ARRIVED -> refusé
    assert sess("p3").post(f"{API}/live/appointment/{ST['appts']['walkin']}/late", json={"minutes": 10}).status_code == 400


def test_doctor_list_has_late_field():
    r = sess("doctor").get(f"{API}/appointments/doctor")
    assert r.status_code == 200
    items = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
    me = [a for a in items if a.get("id") == ST["appts"]["demo"]]
    print("doctor list item", me and {k: me[0].get(k) for k in ("patient_late_min", "status")})
    assert me and me[0].get("patient_late_min") == 20


# --- P2.B retard cabinet (secrétariat)
def test_cabinet_delay():
    s = sess("secretary")
    assert s.post(f"{API}/live/cabinet/delay", json={"minutes": 15}).status_code == 400  # doctor_id requis
    assert s.post(f"{API}/live/cabinet/delay", json={"minutes": 20, "doctor_id": DOC}).status_code == 400
    r = s.post(f"{API}/live/cabinet/delay", json={"minutes": 15, "doctor_id": DOC})
    assert r.status_code == 200 and r.json()["delay_min"] == 15
    c = s.get(f"{API}/live/cabinet", params={"doctor_id": DOC}).json()
    assert c["delay_min"] == 15 and "waitlist" in c
    assert sess("doctor").get(f"{API}/live/cabinet").json()["delay_min"] == 15
    time.sleep(3)
    for k in ("demo", "p2", "p3"):
        n = list(DB.notifications.find({"user_id": ST[k], "title": "Retard annoncé par le cabinet", "created_at": {"$gte": ST["start"]}}, {"_id": 0, "body": 1}))
        print(k, [x["body"] for x in n])
        assert n and "retard de 15 min" in n[0]["body"] and "Dr Mariama Diallo" in n[0]["body"]
    d = sess("demo").get(f"{API}/live/appointment/{ST['appts']['demo']}").json()
    assert d["delay_min"] == 15
    # autre médecin hors cabinet -> 403
    assert s.post(f"{API}/live/cabinet/delay", json={"minutes": 15, "doctor_id": "TEST-unknown"}).status_code in (403, 404)


# --- P2.C liste d'attente
def test_waitlist_join_and_dup():
    for k, a in (("demo", "demo"), ("p2", "p2")):
        r = sess(k).post(f"{API}/waitlist", json={"doctor_id": DOC, "appointment_id": ST["appts"][a]})
        assert r.status_code == 200, r.text
        ST[f"w_{k}"] = r.json()["id"]
        time.sleep(0.05)
    assert sess("demo").post(f"{API}/waitlist", json={"doctor_id": DOC, "appointment_id": ST["appts"]["demo"]}).status_code == 400
    # sans appointment_id, médecin démo -> 404
    assert sess("p3").post(f"{API}/waitlist", json={"doctor_id": DOC}).status_code == 404
    mine = sess("demo").get(f"{API}/waitlist/mine").json()["items"]
    assert any(i["id"] == ST["w_demo"] for i in mine)
    c = sess("secretary").get(f"{API}/live/cabinet", params={"doctor_id": DOC}).json()
    assert c["waitlist"] >= 2


def test_cancel_broadcast_and_claim_race():
    r = sess("p3").post(f"{API}/appointments/{ST['appts']['p3_early']}/cancel", json={"reason": ""})
    print("cancel", r.status_code, r.text[:200])
    assert r.status_code == 200
    time.sleep(3)
    slot0 = ST["slots"][0]
    for k in ("demo", "p2"):
        n = DB.notifications.find_one({"user_id": ST[k], "kind": "waitlist", "created_at": {"$gte": ST["start"]}, "link": {"$regex": slot0}})
        print(k, n and (n["body"][:120], n["link"]))
        assert n and f"w={ST['w_' + k]}" in n["link"] and "tab=creneau" in n["link"]
    # P3 (annule) n'est pas notifié
    assert not DB.notifications.find_one({"user_id": ST["p3"], "kind": "waitlist", "created_at": {"$gte": ST["start"]}})
    o = sess("p2").get(f"{API}/waitlist/offer/{slot0}", params={"w": ST["w_p2"]}).json()
    assert o["taken"] is False
    r1 = sess("demo").post(f"{API}/waitlist/claim", json={"slot_id": slot0, "entry_id": ST["w_demo"]})
    assert r1.status_code == 200, r1.text
    assert r1.json()["slot_id"] == slot0 and r1.json()["start_time"] == ST["slot_times"][0]
    assert DB.slots.find_one({"id": ST["slots"][2]})["is_booked"] is False
    r2 = sess("p2").post(f"{API}/waitlist/claim", json={"slot_id": slot0, "entry_id": ST["w_p2"]})
    print("second claim", r2.status_code, r2.text)
    assert r2.status_code == 409 and "déjà été pris" in r2.json()["detail"]
    assert sess("p2").get(f"{API}/waitlist/offer/{slot0}", params={"w": ST["w_p2"]}).json()["taken"] is True
    assert not DB.waitlist.find_one({"id": ST["w_demo"]})["active"]
    # le créneau 19:00 libéré est proposé à P2 (rdv 19:30)
    time.sleep(3)
    n = DB.notifications.find_one({"user_id": ST["p2"], "kind": "waitlist", "link": {"$regex": ST["slots"][2]}})
    print("chain offer to p2", bool(n))
    assert n


def test_waitlist_leave():
    r = sess("p2").delete(f"{API}/waitlist/{ST['w_p2']}")
    assert r.status_code == 200 and r.json()["active"] is False
    assert not any(i["id"] == ST["w_p2"] for i in sess("p2").get(f"{API}/waitlist/mine").json()["items"])
    assert sess("demo").delete(f"{API}/waitlist/{ST['w_p2']}").status_code == 404


def test_mine_expires_past():
    wid = str(uuid.uuid4())
    DB.waitlist.insert_one({"id": wid, "doctor_id": DOC, "doctor_name": "x", "patient_id": ST["p3"], "patient_name": "TEST", "preferred_dates": [],
                            "active": True, "created_at": datetime.now(timezone.utc).isoformat(),
                            "before": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()})
    items = sess("p3").get(f"{API}/waitlist/mine").json()["items"]
    assert not any(i["id"] == wid for i in items)
    assert DB.waitlist.find_one({"id": wid})["active"] is False
