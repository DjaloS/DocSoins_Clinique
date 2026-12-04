# Iteration 105 : données TEST_ pour admin comptes/abonnements. `python tests/iter105_seed.py setup|code|stepup|token|clean`
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pyotp
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token, create_refresh_token, hash_password  # noqa: E402
from security import encrypt_data  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
F = "/tmp/iter105.json"
PWD = "TEST_Pass105!xyz"
now = datetime.now(timezone.utc)
iso = lambda d: d.isoformat()  # noqa: E731


def user(email, name, role, **extra):
    r = db.users.insert_one({"email": email, "name": name, "role": role, "account_status": "ACTIVE", "password_hash": hash_password(PWD),
                             "token_version": 0, "mfa_enabled": False, "iter105": True, "created_at": iso(now - timedelta(days=2)), **extra})
    return str(r.inserted_id)


def doctor(uid, did, name, city="Conakry"):
    db.doctors.insert_one({"id": did, "user_id": uid, "name": name, "specialty": "Médecin généraliste", "status": "ACTIVE", "is_verified_by_admin": True,
                           "iter105": True, "district": "Kaloum", "address": "TEST_rue 105", "city": city, "phone": "+224 620 10 51 05",
                           "consultation_fee_gnf": 100000, "schedule": {"days": {str(i): [{"start": "08:00", "end": "12:00"}] for i in range(7)}}})


def setup():
    o = {"secret": pyotp.random_base32()}
    o["admin"] = user("test_iter105_admin@docsoins.test", "TEST_Admin Iter105", "admin", admin_role="SUPER_ADMIN", mfa_enabled=True,
                      mfa_secret=encrypt_data(o["secret"]), mfa_backup_codes=[])
    db.admin_users.insert_one({"id": o["admin"], "user_id": o["admin"], "email": "test_iter105_admin@docsoins.test", "first_name": "TEST_Admin",
                               "last_name": "Iter105", "role": "SUPER_ADMIN", "is_active": True, "iter105": True, "created_at": iso(now)})
    for k, name, city in (("docA", "TEST_Dr Alpha Iter105", "Kindia"), ("docB", "TEST_Dr Bravo Iter105", "Conakry"), ("docC", "TEST_Dr Charlie Iter105", "Conakry")):
        o[k] = user(f"test_iter105_{k.lower()}@docsoins.test", name, "doctor")
        o[k + "_id"] = f"TEST105-{k}"
        doctor(o[k], o[k + "_id"], name, city)
        db.subscriptions.insert_one({"user_id": o[k], "plan_name": "ESSAI", "status": "TRIAL", "price_gnf": 0, "iter105": True,
                                     "expires_at": iso(now + timedelta(days=5 if k == "docA" else 40)), "created_at": iso(now - timedelta(days=2))})
    o["sec"] = user("test_iter105_sec@docsoins.test", "TEST_Sec Iter105", "secretary", team_owner_id=o["docA"])
    o["pat1"] = user("test_iter105_pat1@docsoins.test", "TEST_Pat Un Iter105", "patient", birth_date="1990-01-01", login_phone="+224621105105")
    o["pat2"] = user("test_iter105_pat2@docsoins.test", "TEST_Pat Deux Iter105", "patient", birth_date="1990-01-01")
    tmr = (now + timedelta(days=2)).strftime("%Y-%m-%d")
    o["slots"], o["appts"] = [], []
    for i, t in enumerate(("09:00", "09:30", "10:00")):
        sid = f"TEST105-slot{i}"
        db.slots.insert_one({"id": sid, "doctor_id": o["docA_id"], "date": tmr, "start_time": t, "end_time": t[:3] + "30" if t.endswith("00") else t,
                             "is_booked": i < 2, "iter105": True})
        o["slots"].append(sid)
        if i < 2:
            aid = f"TEST105-appt{i}"
            db.appointments.insert_one({"id": aid, "slot_id": sid, "doctor_id": o["docA_id"], "patient_id": o["pat1"], "patient_name": "TEST_Pat Un Iter105",
                                        "date": tmr, "start_time": t, "status": "CONFIRMED", "mode": "IN_PERSON", "iter105": True, "created_at": iso(now)})
            o["appts"].append(aid)
    db.consultations.insert_one({"id": "TEST105-cons", "doctor_user_id": o["docB"], "patient_id": o["pat2"], "iter105": True, "created_at": iso(now)})
    json.dump(o, open(F, "w"))
    return o


def load():
    return json.load(open(F))


def tok(uid):
    u = db.users.find_one({"_id": ObjectId(uid)})
    return create_access_token(uid, u["email"], u["role"], u.get("token_version", 0)), create_refresh_token(uid, u.get("token_version", 0))


def clean():
    o = load() if os.path.exists(F) else {}
    uids = [o[k] for k in ("admin", "docA", "docB", "docC", "sec", "pat1", "pat2") if k in o]
    ids = [ObjectId(u) for u in uids]
    r = {}
    r["users"] = db.users.delete_many({"_id": {"$in": ids}}).deleted_count
    r["admin_users"] = db.admin_users.delete_many({"user_id": {"$in": uids}}).deleted_count
    r["doctors"] = db.doctors.delete_many({"user_id": {"$in": uids}}).deleted_count
    r["subs"] = db.subscriptions.delete_many({"user_id": {"$in": uids}}).deleted_count
    r["pays"] = db.subscription_payments.delete_many({"user_id": {"$in": uids}}).deleted_count
    r["receipts"] = db.admin_receipts.delete_many({"user_id": {"$in": uids}}).deleted_count
    r["slots"] = db.slots.delete_many({"id": {"$in": o.get("slots", [])}}).deleted_count
    r["appts"] = db.appointments.delete_many({"$or": [{"id": {"$in": o.get("appts", [])}}, {"patient_id": {"$in": uids}}, {"doctor_id": {"$in": [o.get("docA_id")]}}]}).deleted_count
    r["cons"] = db.consultations.delete_many({"id": "TEST105-cons"}).deleted_count
    r["audit"] = db.admin_audit_logs.delete_many({"$or": [{"actor_id": {"$in": uids}}, {"target_id": {"$in": uids}}]}).deleted_count
    for c in ("notifications", "trusted_devices", "mfa_challenges", "email_outbox", "outbox", "login_attempts", "user_sessions"):
        try:
            db[c].delete_many({"user_id": {"$in": uids}})
        except Exception:
            pass
    print(r)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "setup":
        print(json.dumps(setup()))
    elif c == "code":
        print(pyotp.TOTP(load()["secret"]).now())
    elif c == "stepup":  # raccourci de test : step-up valide 5 min sans consommer de code TOTP
        db.users.update_one({"_id": ObjectId(load()["admin"])}, {"$set": {"step_up_until": iso(now + timedelta(minutes=5))}})
        print("ok")
    elif c == "token":
        print(" ".join(tok(load()[sys.argv[2]])))
    else:
        clean()
