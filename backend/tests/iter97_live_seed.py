# Iteration 97 : données de test « jour J » + liste d'attente. `python tests/iter97_live_seed.py setup|clean`
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token, hash_password  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DOC = "1ddd8cec-79be-48e0-9975-7124ce827637"
STATE = "/tmp/iter97_state.json"
PWD = "TestDocSoins2026!"


def _tok(u):
    return create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0))


def setup():
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    base = (now + timedelta(minutes=40)).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    pats = []
    for i, nm in ((2, "TEST_Live Kaba"), (3, "TEST_Live Soumah")):
        email = f"test_live_p{i}@docsoins.test"
        db.users.update_one({"email": email}, {"$set": {"name": nm, "role": "patient", "is_test": True, "iter97": True, "account_status": "ACTIVE",
                                                        "password_hash": hash_password(PWD), "phone": f"+22462999000{i}", "birth_date": "1991-01-01",
                                                        "token_version": 0, "created_at": now.isoformat()}}, upsert=True)
        pats.append(db.users.find_one({"email": email}))
    demo = db.users.find_one({"email": "patient@keneya.gn"})
    slots = []
    for k in range(6):
        t = base + timedelta(minutes=30 * k)
        s = {"id": f"iter97-{uuid.uuid4()}", "doctor_id": DOC, "date": today, "start_time": t.strftime("%H:%M"),
             "end_time": (t + timedelta(minutes=30)).strftime("%H:%M"), "is_booked": False, "iter97": True}
        db.slots.insert_one(dict(s))
        slots.append(s)

    def appt(p, s, typ=None, status="CONFIRMED"):
        a = {"id": f"iter97-{uuid.uuid4()}", "slot_id": s["id"] if s else None, "doctor_id": DOC, "doctor_name": "Dr Mariama Diallo",
             "patient_id": str(p["_id"]), "patient_name": p["name"], "patient_phone": p.get("phone"), "date": today,
             "start_time": s["start_time"] if s else now.strftime("%H:%M"), "end_time": s["end_time"] if s else None, "mode": "IN_PERSON",
             "reason": "Consultation", "status": status, "fee_gnf": 0, "payment_status": "PENDING", "booked_by": "patient",
             "created_at": now.isoformat(), "iter97": True}
        if typ:
            a["type"] = typ
        if s:
            db.slots.update_one({"id": s["id"]}, {"$set": {"is_booked": True}})
        db.appointments.insert_one(dict(a))
        return a["id"]
    # slot0 = P3 (sera annulé), slot2 = démo, slot3 = P2 ; un sans-rdv arrivé (P3)
    ids = {"p3_early": appt(pats[1], slots[0]), "demo": appt(demo, slots[2]), "p2": appt(pats[0], slots[3]),
           "walkin": appt(pats[1], None, typ="WALK_IN", status="ARRIVED")}
    doc_u = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    sec_u = db.users.find_one({"email": "secretariat@keneya.gn"})
    st = {"start": now.isoformat(), "today": today, "slots": [s["id"] for s in slots], "slot_times": [s["start_time"] for s in slots],
          "appts": ids, "p2": str(pats[0]["_id"]), "p3": str(pats[1]["_id"]), "demo": str(demo["_id"]),
          "tok": {"demo": _tok(demo), "p2": _tok(pats[0]), "p3": _tok(pats[1]), "doctor": _tok(doc_u), "secretary": _tok(sec_u)}}
    json.dump(st, open(STATE, "w"))
    print(json.dumps({k: v for k, v in st.items() if k != "tok"}, indent=1))


def tokens():
    st = json.load(open(STATE))
    for k, email in (("demo", "patient@keneya.gn"), ("p2", "test_live_p2@docsoins.test"), ("p3", "test_live_p3@docsoins.test"),
                     ("doctor", "dr.diallo@keneya.gn"), ("secretary", "secretariat@keneya.gn")):
        st["tok"][k] = _tok(db.users.find_one({"email": email}))
    json.dump(st, open(STATE, "w"))


def clean():
    st = json.load(open(STATE))
    pids = [st["p2"], st["p3"]]
    print("appts", db.appointments.delete_many({"iter97": True}).deleted_count)
    print("slots", db.slots.delete_many({"iter97": True}).deleted_count)
    print("waitlist", db.waitlist.delete_many({"patient_id": {"$in": pids + [st["demo"]]}, "created_at": {"$gte": st["start"]}}).deleted_count)
    print("delays", db.cabinet_delays.delete_many({"doctor_id": DOC, "date": st["today"]}).deleted_count)
    staff = [str(db.users.find_one({"email": e})["_id"]) for e in ("dr.diallo@keneya.gn", "secretariat@keneya.gn")]
    print("notifs", db.notifications.delete_many({"user_id": {"$in": pids + [st["demo"]] + staff}, "created_at": {"$gte": st["start"]}}).deleted_count)
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(p) for p in pids]}, "iter97": True}).deleted_count)
    print("free demo slots", db.slots.count_documents({"doctor_id": DOC, "date": {"$gte": st["today"]}, "is_booked": False}))


if __name__ == "__main__":
    {"setup": setup, "clean": clean, "tokens": tokens}[sys.argv[1]]()
