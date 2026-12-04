# Iteration 55 UI seed/cleanup for care-access screens. Usage: python tests/_seed_iter55_ui.py seed|clean
import json
import os
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402
from security import encrypt_json  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TAG = "ui55"
now = datetime.now(timezone.utc)
NOW = now.isoformat()


def clean():
    users = list(db.users.find({"email": {"$regex": f"^test_.*_{TAG}@example.com$"}}, {"_id": 1}))
    ids = [u["_id"] for u in users]
    sids = [str(i) for i in ids]
    for c in ("record_shares", "care_codes", "record_access_log", "emergency_access", "appointments", "patient_records",
              "prescriptions", "medical_reports", "consultations"):
        db[c].delete_many({"patient_id": {"$in": sids}})
    db.users.delete_many({"_id": {"$in": ids}})
    db.doctors.delete_many({"id": {"$regex": f"^test-doc-.*-{TAG}$"}})
    db.subscriptions.delete_many({"user_id": {"$in": sids}})
    db.notifications.delete_many({"user_id": {"$in": sids}})


def seed():
    clean()
    out = {}

    def user(role, name, **kw):
        d = {"email": f"test_{role}_{name.lower()}_{TAG}@example.com", "name": f"TEST {name}", "role": role, "token_version": 0,
             "account_status": "ACTIVE", "created_at": NOW, "last_seen_at": NOW, **kw}
        if role == "doctor":
            d["mfa_enabled"] = True
        d["_id"] = db.users.insert_one(d).inserted_id
        out[name] = {"id": str(d["_id"]), "token": create_access_token(str(d["_id"]), d["email"], role, 0)}
        return d

    for n in ("DocA", "DocB"):
        u = user("doctor", n)
        db.doctors.insert_one({"id": f"test-doc-{n.lower()}-{TAG}", "user_id": str(u["_id"]), "name": f"Dr TEST {n}",
                               "specialty": "Médecine générale", "status": "ACTIVE", "district": "Kaloum", "consultation_fee_gnf": 100000})
        out[n]["doctor_id"] = f"test-doc-{n.lower()}-{TAG}"
    p = user("patient", "Pat", phone="+224 622 11 22 33", birth_date="1990-05-05")
    pid = str(p["_id"])
    db.patient_records.insert_one({"id": f"test-rec-{TAG}", "patient_id": pid, "patient_name": p["name"],
                                   "fields": {k: encrypt_json(v) for k, v in {"allergies": ["Pénicilline"], "antecedents": "TEST_ANTECEDENTS",
                                              "treatments": "TEST_TREATMENTS", "blood_type": "A+", "vitals": {}, "pregnant": False,
                                              "due_date": None, "breastfeeding": False}.items()},
                                   "clinical_notes": [], "vitals_history": [], "updated_at": NOW})
    appt_id = f"test-appt-{TAG}"
    db.appointments.insert_one({"id": appt_id, "doctor_id": out["DocA"]["doctor_id"], "doctor_name": "Dr TEST DocA", "patient_id": pid,
                                "patient_name": p["name"], "patient_phone": p["phone"], "status": "ARRIVED", "type": "WALK_IN",
                                "reason": "TEST fièvre", "mode": "IN_PERSON", "date": now.strftime("%Y-%m-%d"),
                                "start_time": now.strftime("%H:%M"), "fee_gnf": 100000, "payment_status": "PENDING", "created_at": NOW})
    db.record_shares.insert_one({"patient_id": pid, "doctor_id": out["DocB"]["doctor_id"], "active": True, "basis": "share", "created_at": NOW})
    db.record_access_log.insert_one({"patient_id": pid, "doctor_user_id": out["DocB"]["id"], "doctor_name": "Dr TEST DocB",
                                     "basis": "share", "what": "Dossier médical", "reason": None, "at": NOW})
    out["appt_id"] = appt_id
    out["pid"] = pid
    print(json.dumps(out))


if __name__ == "__main__":
    seed() if sys.argv[1] == "seed" else clean()
