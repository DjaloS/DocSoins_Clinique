# Iteration 79 – DocSoins parts A (generic/available search), B (e-mail gate), C (demo quick-login without Turnstile), A8 seed review.
# Uses permanent TEST- accounts + seeded admin (JWT minted). Run with -n 0. Restores every value it changes (e-mail re-enabled).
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
DID = "TEST-doctor"
ORIG_DOC = DB.doctors.find_one({"id": DID}, {"_id": 0})
ORIG_NOTIF = (DB.app_settings.find_one({"_id": "global"}, {"notifications": 1}) or {}).get("notifications")
STATE = {"slots": [], "appts": []}
TOUCH = ("is_test", "schedule")


def sess(role):
    u = DB.users.find_one({"role": "admin"}) if role == "admin" else DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


def bust():
    d = DB.doctors.find_one({"id": DID}, {"_id": 0})
    b = {"name": d["name"], "specialty": d.get("specialty"), "secondary_specialties": d.get("secondary_specialties") or [],
         "onmg_number": d.get("onmg_number"), "district": d.get("district"), "consultation_fee_gnf": d.get("consultation_fee_gnf") or 0}
    sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=b)


def search(q):
    r = requests.get(f"{BASE_URL}/api/search", params={"q": q})
    assert r.status_code == 200, r.text
    return r.json()


def set_email(on: bool):
    a = sess("admin")
    n = a.get(f"{BASE_URL}/api/admin/notifications").json()
    ch = {k: {f: v.get(f) for f in ("enabled", "provider", "daily_quota", "phone_number_id", "business_account_id", "from_number")}
          for k, v in n["channels"].items()}
    ch["email"]["enabled"] = on
    r = a.put(f"{BASE_URL}/api/admin/notifications", json={"channels": ch, "usages": n["usages"]})
    assert r.status_code == 200, r.text
    assert r.json()["channels"]["email"]["enabled"] is on


@pytest.fixture(scope="module", autouse=True)
def setup_restore():
    STATE["t0"] = datetime.now(timezone.utc).isoformat()
    DB.doctors.update_one({"id": DID}, {"$unset": {"is_test": ""}, "$set": {"schedule": {"duration": 30, "days": {str(i): [["09:00", "16:00"]] for i in range(6)}, "closed_dates": []}}})
    sid = f"TEST_slot_{uuid.uuid4().hex[:8]}"
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    DB.slots.insert_one({"id": sid, "doctor_id": DID, "date": tomorrow, "start_time": "08:00", "end_time": "08:30", "is_booked": False})
    STATE["slots"].append(sid)
    bust()
    yield
    o = ORIG_DOC
    st = {k: o[k] for k in TOUCH if k in o}
    un = {k: "" for k in TOUCH if k not in o}
    DB.doctors.update_one({"id": DID}, {"$set": st, **({"$unset": un} if un else {})})
    if ORIG_NOTIF is not None:
        DB.app_settings.update_one({"_id": "global"}, {"$set": {"notifications": ORIG_NOTIF}})
    DB.slots.delete_many({"id": {"$in": STATE["slots"]}})
    DB.appointments.delete_many({"id": {"$in": STATE["appts"]}})
    DB.email_log.delete_many({"at": {"$gte": STATE["t0"]}, "to": {"$regex": "^te"}})
    pu = DB.users.find_one({"email": TA.ACCOUNTS["patient"][0]})
    DB.notifications.delete_many({"user_id": str(pu["_id"]), "created_at": {"$gte": STATE["t0"]}})
    bust()


# ---------- A1: generic queries -> all public doctors, généralistes first
@pytest.mark.parametrize("q", ["medecin", "médecin", "docteur", "dr", "Médecins"])
def test_a1_generic_all_doctors(q):
    d = search(q)
    assert d["generic"] is True
    names = [x["name"] for x in d["doctors"]]
    specs = [x["specialty"] for x in d["doctors"]]
    assert "Dr TEST-Medecin Bah" in names, names
    assert any(s != "Médecin généraliste" for s in specs), specs  # not only généralistes
    # généralistes first
    first_other = next(i for i, s in enumerate(specs) if s != "Médecin généraliste")
    assert all(s != "Médecin généraliste" for s in specs[first_other:]), specs
    assert all(x["secondary"] is False for x in d["doctors"])
    assert d["available"] == []


# ---------- A2: no pediatrician -> empty doctors + available (max 3, sorted by next slot)
def test_a2_pediatre_available():
    d = search("pediatre")
    assert d["specialty"]["id"] == "pediatre"
    assert d["doctors"] == []
    av = d["available"]
    assert 1 <= len(av) <= 3
    slots = [a["next_slot"] for a in av]
    assert slots == sorted(slots)
    assert DID in [a["id"] for a in av]  # TEST slot tomorrow 08:00
    for a in av:
        assert {"id", "name", "specialty", "district", "next_slot"} <= set(a)


# ---------- A3: /available endpoint
def test_a3_available_endpoint():
    r = requests.get(f"{BASE_URL}/api/search/available")
    assert r.status_code == 200
    items = r.json()["items"]
    assert 1 <= len(items) <= 4
    assert [i["next_slot"] for i in items] == sorted(i["next_slot"] for i in items)
    assert all(not i["name"].startswith("Dr Mariama") for i in items)  # demo doctor hidden
    assert requests.get(f"{BASE_URL}/api/search/available", params={"limit": 9}).status_code == 422


# ---------- B1: e-mail gate (disable -> booking mails skipped, test kind still sent) then re-enable
def test_b1_email_gate_disabled_booking_skipped():
    set_email(False)
    try:
        r = sess("patient").post(f"{BASE_URL}/api/appointments/book", json={"slot_id": STATE["slots"][0], "reason": "TEST_iter79"})
        assert r.status_code in (200, 201), r.text
        STATE["appts"].append(r.json().get("id") or r.json().get("appointment", {}).get("id"))
        import time
        time.sleep(3)
        logs = list(DB.email_log.find({"at": {"$gte": STATE["t0"]}}, {"_id": 0}))
        assert logs, "no email_log rows"
        booking = [x for x in logs if x["kind"] not in TA_ACCOUNT_KINDS]
        assert booking and all(x["status"] == "skipped" for x in booking), logs
        assert any("désactivé" in (x.get("error") or "") for x in booking), booking
        # account kinds ('security', 'test') still go through: call mailer.deliver with Brevo stubbed
        import asyncio
        import mailer
        import notifications as N

        async def fake(*a, **k):
            return "sent", "TEST_mid", None

        async def run():
            mailer._brevo = fake
            sec = await mailer.deliver(None, "security", "TEST_sec", ["x"], email="test-patient@docsoins.test", in_app=False)
            tst = await mailer.deliver(None, "test", "TEST_t", ["x"], email="test-patient@docsoins.test", in_app=False)
            conf = await mailer.deliver(None, "confirmation", "TEST_c", ["x"], email="test-patient@docsoins.test", in_app=False)
            ne = await N.send_email(to="test-patient@docsoins.test", subject="TEST", html="<p>x</p>")
            return sec, tst, conf, ne
        sec, tst, conf, ne = asyncio.run(run())
        assert (sec, tst, conf, ne) == ("sent", "sent", "skipped", False), (sec, tst, conf, ne)
    finally:
        set_email(True)


TA_ACCOUNT_KINDS = {"security", "test", "password_reset", "verify_email", "admin_login"}


def test_b1_email_reenabled():
    r = sess("admin").get(f"{BASE_URL}/api/admin/notifications")
    assert r.json()["channels"]["email"]["enabled"] is True


# ---------- C1: demo quick-login without Turnstile in preview; non-demo still requires Turnstile
@pytest.mark.parametrize("email", ["dr.diallo@keneya.gn", "secretariat@keneya.gn", "patient@keneya.gn"])
def test_c1_demo_login_no_turnstile(email):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": "Passer123!"},
                      headers={"Origin": BASE_URL})
    assert r.status_code == 200, r.text
    j = r.json()
    assert not j.get("mfa_required"), f"{email}: quick-login blocked by MFA challenge"
    assert "access_token" in r.cookies or j.get("user")


def test_c1_non_demo_requires_turnstile():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "nobody.docsoins.iter79@gmail.com", "password": "TestDocSoins2026!"},
                      headers={"Origin": BASE_URL})
    assert r.status_code in (400, 401, 403), r.text


# ---------- A8: seed review
def test_a8_seed_code():
    src = open("/app/backend/seed.py").read()
    i = src.index("if not demo_enabled(None)")
    assert src.index('_ensure_user("dr.diallo@keneya.gn"') > i
    body = src[src.index("async def seed_all"):src.index("async def _hide_demo_doctors")]
    assert "seed_doctors(" not in body and "seed_slots(" not in body
    assert "_purge_examples()" in body
