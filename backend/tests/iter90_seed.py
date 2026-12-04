# Iteration 90 : accord d'accès au dossier à la prise de RDV + annulations. `python tests/iter90_seed.py setup|cleanup`
# setup écrit /tmp/iter90.json (ids + cookies). Tout est marqué iter90:True / id TEST-iter90-* et supprimé par cleanup.
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token, create_refresh_token, hash_password  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DID, CLINIC = "TEST-iter90-doc", "TEST-iter90-clinic"
PWD = "TestIter90!x"
PATIENTS = ["norec", "rec", "shared", "revoked", "today", "future", "cancelled", "oral", "walkin", "cancel"]


def _user(email, name, role, extra):
    now = datetime.now(timezone.utc).isoformat()
    db.users.update_one({"email": email}, {"$set": {"name": name, "role": role, "account_status": "ACTIVE", "iter90": True,
                                                     "password_hash": hash_password(PWD), "mfa_enabled": role != "patient", **extra},
                                            "$setOnInsert": {"token_version": 0, "created_at": now}}, upsert=True)
    u = db.users.find_one({"email": email})
    return {"uid": str(u["_id"]), "email": email,
            "access_token": create_access_token(str(u["_id"]), email, role, u.get("token_version", 0)),
            "refresh_token": create_refresh_token(str(u["_id"]), u.get("token_version", 0))}


def setup():
    out = {"doctor": _user("test-iter90-doc@docsoins.local", "Dr TEST-Iter Kourouma", "doctor", {"phone": "+224620000901"})}
    sched = {"days": {str(i): [["08:00", "23:45"]] for i in range(7)}, "duration": 15, "closed_dates": []}
    db.doctors.update_one({"id": DID}, {"$set": {"user_id": out["doctor"]["uid"], "name": "Dr TEST-Iter Kourouma", "specialty": "Médecin généraliste",
                                                 "status": "ACTIVE", "is_verified_by_admin": True, "clinic_id": CLINIC, "iter90": True,
                                                 "district": "Kaloum", "city": "Conakry", "address": "TEST rue 90", "phone": "+224 620 00 09 01",
                                                 "consultation_fee_gnf": 150000, "schedule": sched, "onmg_number": "TEST-90"}}, upsert=True)
    out["secretary"] = _user("test-iter90-sec@docsoins.local", "TEST-Iter Secretaire", "secretary",
                             {"clinic_id": CLINIC, "team_owner_id": out["doctor"]["uid"]})
    db.secretariat_options.update_one({"owner_id": out["doctor"]["uid"]}, {"$set": {"owner_id": out["doctor"]["uid"], "enabled": True, "seats": 2, "iter90": True}}, upsert=True)
    exp = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    db.subscriptions.update_one({"doctor_user_id": out["doctor"]["uid"]}, {"$set": {"user_id": out["doctor"]["uid"], "plan_name": "CABINET",
                                "status": "ACTIVE", "active": True, "iter90": True, "expires_at": exp}}, upsert=True)
    now = datetime.now(timezone.utc)
    for i, k in enumerate(PATIENTS):
        out[k] = _user(f"test-iter90-{k}@docsoins.local", f"TEST-Iter90 {k}", "patient", {"birth_date": "1990-01-01", "sex": "F", "phone": f"+22462100{i:04d}"})
        for staff in ("secretary", "doctor"):
            db.patient_lookups.insert_one({"user_id": out[staff]["uid"], "found_id": out[k]["uid"], "at": now.isoformat(), "iter90": True})
    for k in ("rec", "shared", "revoked", "today", "future", "cancelled", "oral", "walkin"):
        db.consultations.update_one({"id": f"TEST-iter90-c-{k}"}, {"$set": {"patient_id": out[k]["uid"], "doctor_id": "TEST-other", "iter90": True, "client_ref": f"TEST-iter90-{k}", "doctor_user_id": "TEST-other",
                                                                         "created_at": now.isoformat()}}, upsert=True)
    for k in ("shared", "revoked"):
        db.record_shares.update_one({"patient_id": out[k]["uid"], "doctor_id": DID}, {"$set": {"active": True, "basis": "share", "iter90": True,
                                                                                               "created_at": now.isoformat()}}, upsert=True)
    # créneaux : aujourd'hui (fin de journée), demain, J+3
    today, tom, d3 = now.date().isoformat(), (now + timedelta(days=1)).date().isoformat(), (now + timedelta(days=3)).date().isoformat()
    slots = {}
    base_min = now.hour * 60 + now.minute + 10
    for n in range(4):  # aujourd'hui, si possible
        m = base_min + n * 5
        if m < 24 * 60 - 1:
            slots[f"today{n}"] = (today, f"{m // 60:02d}:{m % 60:02d}")
    for n in range(12):
        slots[f"tom{n}"] = (tom, f"{9 + n // 4:02d}:{(n % 4) * 15:02d}")
        slots[f"d3_{n}"] = (d3, f"{9 + n // 4:02d}:{(n % 4) * 15:02d}")
    out["slots"] = {}
    for k, (d, t) in slots.items():
        sid = f"TEST-iter90-s-{k}"
        h, mi = map(int, t.split(":"))
        end = f"{(h * 60 + mi + 15) // 60 % 24:02d}:{(h * 60 + mi + 15) % 60:02d}"
        db.slots.update_one({"id": sid}, {"$set": {"doctor_id": DID, "date": d, "start_time": t, "end_time": end, "is_booked": False,
                                                   "mode": "IN_PERSON", "iter90": True}}, upsert=True)
        out["slots"][k] = sid
    out["did"] = DID
    json.dump(out, open("/tmp/iter90.json", "w"), indent=1)
    return out


def cleanup():
    uids = [str(u["_id"]) for u in db.users.find({"iter90": True}, {"_id": 1})]
    appts = [a["id"] for a in db.appointments.find({"$or": [{"doctor_id": DID}, {"patient_id": {"$in": uids}}]}, {"id": 1})]
    r = {}
    r["appointments"] = db.appointments.delete_many({"id": {"$in": appts}}).deleted_count
    r["slots"] = db.slots.delete_many({"doctor_id": DID}).deleted_count
    for c in ("record_shares", "record_access_log", "consultations", "prescriptions", "patient_documents", "patient_records", "walkin_codes"):
        r[c] = db[c].delete_many({"patient_id": {"$in": uids}}).deleted_count
    for c in ("notifications", "sessions", "refresh_tokens", "audit_logs", "trusted_devices", "login_events", "patient_lookups"):
        r[c] = db[c].delete_many({"user_id": {"$in": uids}}).deleted_count
    r["invoices"] = db.invoices.delete_many({"doctor_id": DID}).deleted_count
    import hashlib
    hashes = [hashlib.sha256(u["email"].lower().encode()).hexdigest() for u in db.users.find({"iter90": True}, {"email": 1})]
    r["email_log"] = db.email_log.delete_many({"to_hash": {"$in": hashes}}).deleted_count
    r["subs"] = db.subscriptions.delete_many({"iter90": True}).deleted_count
    r["secopt"] = db.secretariat_options.delete_many({"iter90": True}).deleted_count
    r["doctors"] = db.doctors.delete_many({"id": DID}).deleted_count
    r["users"] = db.users.delete_many({"iter90": True}).deleted_count
    print(json.dumps(r))


if __name__ == "__main__":
    print(json.dumps(setup(), indent=1)[:300] if sys.argv[1] == "setup" else cleanup())
