# Iteration 78 – Corrections DocSoins: e-mail channel + confirmation/reminder mails (1), directory without examples (2),
# uniform practitioner specialty names (3), secondary specialties only after admin check (4), WhatsApp provider field clearing (5).
# Uses permanent TEST- accounts + seeded admin (JWT minted). Run with -n 0. Restores every value it changes.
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
DID = "TEST-doctor"
KALOUM = DB.clinics.find_one({"name": "Centre Médical de Kaloum"}, {"_id": 0})
ORIG_DOC = DB.doctors.find_one({"id": DID}, {"_id": 0})
ORIG_NOTIF = (DB.app_settings.find_one({"_id": "global"}, {"notifications": 1}) or {}).get("notifications")
STATE = {}
TOUCH = ("is_test", "schedule", "specialty", "secondary_specialties", "secondary_review", "consultation_fee_gnf", "district", "name")


def sess(role):
    u = DB.users.find_one({"role": "admin"}) if role == "admin" else DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


def body(**kw):
    d = DB.doctors.find_one({"id": DID}, {"_id": 0})
    b = {"name": d["name"], "specialty": d.get("specialty"), "secondary_specialties": d.get("secondary_specialties") or [],
         "onmg_number": d.get("onmg_number"), "district": d.get("district"), "consultation_fee_gnf": d.get("consultation_fee_gnf") or 0}
    b.update(kw)
    return b


def search(q):
    r = requests.get(f"{BASE_URL}/api/search", params={"q": q})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module", autouse=True)
def setup_restore():
    # TEST doctor temporarily public (no is_test + schedule) so it can be searched / booked.
    DB.doctors.update_one({"id": DID}, {"$unset": {"is_test": ""}, "$set": {"schedule": {"duration": 30, "days": {str(i): [["09:00", "16:00"]] for i in range(6)}, "closed_dates": []}}})
    sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=body())  # bust search cache
    yield
    o = ORIG_DOC
    st = {k: o[k] for k in TOUCH if k in o}
    un = {k: "" for k in TOUCH if k not in o}
    DB.doctors.update_one({"id": DID}, {"$set": st, **({"$unset": un} if un else {})})
    if KALOUM:
        DB.clinics.replace_one({"id": KALOUM["id"]}, KALOUM)
    if ORIG_NOTIF is not None:
        DB.app_settings.update_one({"_id": "global"}, {"$set": {"notifications": ORIG_NOTIF}})
    for k in ("appt", "slot"):
        if STATE.get(k):
            getattr(DB, "appointments" if k == "appt" else "slots").delete_one({"id": STATE[k]})
    if STATE.get("mail_ids"):
        DB.email_log.delete_many({"id": {"$in": STATE["mail_ids"]}})
    if STATE.get("t0"):
        pu = DB.users.find_one({"email": TA.ACCOUNTS["patient"][0]})
        DB.notifications.delete_many({"user_id": str(pu["_id"]), "created_at": {"$gte": STATE["t0"]}})
    DB.doctors.update_one({"id": DID}, {"$set": {"is_test": True}})
    sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=body())


# ---------- 1: e-mail channel, confirmation + reminder
def test_01_email_channel_enabled():
    r = sess("admin").get(f"{BASE_URL}/api/admin/notifications")
    assert r.status_code == 200
    assert r.json()["channels"]["email"]["enabled"] is True


def test_02_booking_confirmation_and_reminder_mail():
    STATE["t0"] = datetime.now(timezone.utc).isoformat()
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    sid = f"TEST_slot_{uuid.uuid4().hex[:8]}"
    DB.slots.insert_one({"id": sid, "doctor_id": DID, "date": tomorrow, "start_time": "10:00", "end_time": "10:30", "is_booked": False})
    STATE["slot"] = sid
    r = sess("patient").post(f"{BASE_URL}/api/appointments/book", json={"slot_id": sid, "reason": "TEST_iter78"})
    assert r.status_code == 200, r.text
    STATE["appt"] = r.json()["id"]
    assert r.json()["status"] == "CONFIRMED"
    time.sleep(6)
    logs = list(DB.email_log.find({"at": {"$gte": STATE["t0"]}, "to": {"$regex": "^te"}}, {"_id": 0}))
    STATE["mail_ids"] = [x["id"] for x in logs]
    conf = [x for x in logs if x["kind"] == "appointment"]
    assert conf, f"no confirmation mail logged: {logs}"
    assert conf[0]["status"] == "sent", conf
    # reminder via existing endpoint (uses _email_reminder, same as cron send_due_reminders)
    r = sess("doctor").post(f"{BASE_URL}/api/appointments/{STATE['appt']}/remind")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "sent"
    logs = list(DB.email_log.find({"at": {"$gte": STATE["t0"]}, "kind": "reminder", "to": {"$regex": "^te"}}, {"_id": 0}))
    STATE["mail_ids"] += [x["id"] for x in logs]
    assert logs and logs[0]["status"] == "sent"
    a = DB.appointments.find_one({"id": STATE["appt"]})
    assert a["reminder_status"] == "sent"


# ---------- 2: directory without example data
@pytest.mark.parametrize("q", ["pediatre", "medecin", "mal de dents"])
def test_03_no_example_data(q):
    d = search(q)
    for x in d["doctors"] + d["establishments"] + d["emergencies"]:
        assert "exemple" not in x["name"].lower(), x
        assert not x.get("example"), x


def test_04_clinic_specialty_toggle():
    assert KALOUM
    a = sess("admin")
    url = f"{BASE_URL}/api/search/admin/clinics/{KALOUM['id']}"
    assert a.put(url, json={"type": "centre", "specialties": [], "emergency_24h": False, "listed": True}).status_code == 200
    assert KALOUM["id"] not in [e["id"] for e in search("pediatre")["establishments"]]
    assert a.put(url, json={"type": "centre", "specialties": ["pediatre"], "emergency_24h": False, "listed": True}).status_code == 200
    assert KALOUM["id"] in [e["id"] for e in search("pediatre")["establishments"]]
    assert a.put(url, json={"type": "centre", "specialties": [], "emergency_24h": False, "listed": True}).status_code == 200
    assert KALOUM["id"] not in [e["id"] for e in search("pediatre")["establishments"]]


def test_05_popular_searches_real_only():
    items = requests.get(f"{BASE_URL}/api/doctors/popular-searches").json()["items"]
    public = {(d["specialty"], d.get("district")) for d in DB.doctors.find({"is_demo": {"$ne": True}, "is_verified_by_admin": True})}
    assert items
    for it in items:
        assert (it["specialty"], it["district"]) in public, it
    assert any(i["specialty"] == "Cardiologue" and i["district"] == "Dixinn" for i in items)


# ---------- 3: uniform names
def test_06_meta_practitioner_names():
    sp = requests.get(f"{BASE_URL}/api/doctors/meta").json()["specialties"]
    for x in ("Médecin généraliste", "Pédiatre", "Gynécologue", "Cardiologue"):
        assert x in sp
    for x in ("Médecine Générale", "Pédiatrie", "Cardiologie"):
        assert x not in sp


def test_07_db_converted():
    assert DB.doctors.count_documents({"specialty": {"$in": ["Médecine Générale", "Pédiatrie", "Cardiologie", "Gynécologie-Obstétrique"]}}) == 0
    assert DB.doctors.count_documents({"name": {"$regex": r"^Dr\."}}) == 0


def test_08_alias_normalised_and_fee_saved():
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=body(specialty="Médecine Générale", consultation_fee_gnf=120000))
    assert r.status_code == 200, r.text
    d = DB.doctors.find_one({"id": DID})
    assert d["specialty"] == "Médecin généraliste" and d["consultation_fee_gnf"] == 120000
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=body(consultation_fee_gnf=100000))
    assert r.status_code == 200


# ---------- 4: secondary specialties
def test_09_pending_secondary_hidden():
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=body(secondary_specialties=["Pédiatre"]))
    assert r.status_code == 200, r.text
    assert DB.doctors.find_one({"id": DID})["secondary_review"] == {"Pédiatre": "PENDING"}
    assert DID not in [d["id"] for d in search("pediatre")["doctors"]]
    p = requests.get(f"{BASE_URL}/api/doctors/{DID}").json()
    assert p["secondary_specialties"] == [] and "secondary_review" not in p


def test_10_approve_then_remove():
    a = sess("admin")
    url = f"{BASE_URL}/api/search/admin/doctors/{DID}/secondary"
    assert a.put(url, json={"specialty": "Pédiatre", "action": "approve"}).status_code == 200
    hit = [d for d in search("pediatre")["doctors"] if d["id"] == DID]
    assert hit and hit[0]["secondary"] is True and hit[0]["also"] == ["Pédiatre"] and hit[0]["specialty"] == "Médecin généraliste"
    assert requests.get(f"{BASE_URL}/api/doctors/{DID}").json()["secondary_specialties"] == ["Pédiatre"]
    assert a.put(url, json={"specialty": "Pédiatre", "action": "remove"}).status_code == 200
    assert DID not in [d["id"] for d in search("pediatre")["doctors"]]
    assert requests.get(f"{BASE_URL}/api/doctors/{DID}").json()["secondary_specialties"] == []
    assert DB.doctors.find_one({"id": DID})["secondary_specialties"] == []
    r = a.put(url, json={"specialty": "Pédiatre", "action": "remove"})
    assert r.status_code == 404 and "spécialité secondaire" in r.json()["detail"]


# ---------- 5: WhatsApp provider switching
def _notif(provider, **wa):
    ch = {k: {kk: v.get(kk) for kk in ("enabled", "provider", "daily_quota") if v.get(kk) is not None} for k, v in ORIG_NOTIF["channels"].items()}
    ch["whatsapp"] = {"enabled": False, "provider": provider, "daily_quota": 100, **wa}
    return {"channels": ch, "usages": ORIG_NOTIF["usages"]}


def test_11_whatsapp_switch_clears_fields():
    a = sess("admin")
    r = a.put(f"{BASE_URL}/api/admin/notifications", json=_notif("meta", phone_number_id="TEST123", business_account_id="TEST456"))
    assert r.status_code == 200, r.text
    assert r.json()["channels"]["whatsapp"]["phone_number_id"] == "TEST123"
    r = a.put(f"{BASE_URL}/api/admin/notifications", json=_notif("twilio", phone_number_id="TEST123", business_account_id="TEST456", from_number="+14155238886"))
    w = r.json()["channels"]["whatsapp"]
    assert w["phone_number_id"] == "" and w["business_account_id"] == "" and w["from_number"] == "+14155238886"
    r = a.post(f"{BASE_URL}/api/admin/notifications/test", json={"channel": "whatsapp", "to": "620000000"})
    assert r.status_code in (400, 409, 502) and r.json().get("detail")
    r = a.put(f"{BASE_URL}/api/admin/notifications", json=_notif("", from_number="+14155238886"))
    w = r.json()["channels"]["whatsapp"]
    assert w["provider"] == "" and w["from_number"] == "" and w["phone_number_id"] == ""
    assert r.json()["channels"]["email"]["enabled"] is True
