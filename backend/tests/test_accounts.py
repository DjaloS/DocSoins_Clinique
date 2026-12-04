# Comptes de test permanents (préfixe TEST-) : `python tests/test_accounts.py [setup|token <role>|reset]`
# Idempotent. Jamais supprimés par les nettoyages ; masqués de l'annuaire public (is_test).
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token, hash_password  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = "TestDocSoins2026!"
CLINIC = "TEST-clinic"
DOC_ID = "TEST-doctor"
SIG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
ACCOUNTS = {
    "doctor": ("test-medecin@docsoins.test", "Dr TEST-Medecin Bah"),
    "doctor2": ("test-medecin2@docsoins.test", "Dr TEST-Autre Camara"),
    "secretary": ("test-secretaire@docsoins.test", "TEST-Mariama Sylla"),
    "patient": ("test-patient@docsoins.test", "TEST-Patient Diallo"),
}


def _user(key: str, role: str, extra: dict) -> str:
    email, name = ACCOUNTS[key]
    now = datetime.now(timezone.utc).isoformat()
    db.users.update_one({"email": email}, {"$set": {"name": name, "role": role, "is_test": True, "account_status": "ACTIVE",
                                                     "password_hash": hash_password(PWD), "mfa_enabled": False, **extra},
                                            "$setOnInsert": {"token_version": 0, "created_at": now}}, upsert=True)
    return str(db.users.find_one({"email": email})["_id"])


def setup() -> dict:
    out = {}
    for key, did in (("doctor", DOC_ID), ("doctor2", "TEST-doctor2")):
        uid = _user(key, "doctor", {})
        db.doctors.update_one({"id": did}, {"$set": {"user_id": uid, "name": ACCOUNTS[key][1], "specialty": "Médecin généraliste",
                                                     "status": "ACTIVE", "is_verified_by_admin": True, "is_test": True, "clinic_id": CLINIC if key == "doctor" else None,
                                                     "onmg_number": "TEST-ONMG-1", "consultation_fee_gnf": 100000, "district": "Kaloum",
                                                     "signature_png": SIG}}, upsert=True)
        out[key] = {"uid": uid, "did": did}
    out["secretary"] = {"uid": _user("secretary", "secretary", {"clinic_id": CLINIC, "team_owner_id": out["doctor"]["uid"]})}
    db.secretariat_options.update_one({"owner_id": out["doctor"]["uid"]}, {"$set": {"owner_id": out["doctor"]["uid"], "enabled": True, "seats": 2}}, upsert=True)
    out["patient"] = {"uid": _user("patient", "patient", {"birth_date": "1990-05-12", "sex": "M", "phone": "+224600000999"})}
    exp = (datetime.now(timezone.utc) + timedelta(days=3650)).isoformat()
    db.subscriptions.update_one({"doctor_user_id": out["doctor"]["uid"]}, {"$set": {"user_id": out["doctor"]["uid"], "plan_name": "CABINET",
                                "status": "ACTIVE", "active": True, "is_test": True, "expires_at": exp}}, upsert=True)
    for k, v in out.items():
        v["email"], v["password"] = ACCOUNTS[k][0], PWD
    json.dump(out, open("/tmp/test_accounts.json", "w"))
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "setup"
    o = setup()
    if cmd == "token":
        role = sys.argv[2]
        u = db.users.find_one({"email": ACCOUNTS[role][0]})
        print(create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    else:
        print(json.dumps(o, indent=1))
