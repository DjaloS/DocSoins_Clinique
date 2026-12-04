# Iteration 101 : comptes téléphone TEST pour les tests UI (Turnstile réel en aperçu). `python tests/iter101_ui_prep.py [clean]`
import asyncio
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
from test_iter101_phone_auth import DB, LOOP, inproc, S  # noqa: E402
from bson import ObjectId  # noqa: E402

OUT = "/tmp/iter101_ui.json"
PW = "TESTpass123"

if sys.argv[1:] == ["clean"]:
    d = json.load(open(OUT))
    for uid in d["ids"]:
        DB.users.delete_one({"_id": ObjectId(uid)})
        DB.record_access_log.delete_many({"patient_id": uid})
        DB.record_shares.delete_many({"patient_id": uid})
        DB.notifications.delete_many({"user_id": uid})
        DB.password_resets.delete_many({"user_id": uid}); DB.password_reset_tokens.delete_many({"user_id": uid})
    for ua in d["uas"]:
        DB.phone_signups.delete_many({"device": hashlib.sha256(f"127.0.0.1|{ua}".encode()).hexdigest()})
    DB.login_attempts.delete_many({"email": {"$regex": "^phone:\\+22462212345"}})
    print("cleaned")
    sys.exit()

out = {"ids": [], "uas": []}


def reg(key, name, phone):
    r, tok = inproc("/api/auth/phone/register", {"name": name, "phone": phone, "country": "GN", "password": PW, "turnstile_token": "x"})
    assert r.status_code == 200, r.text
    out[key] = {"user": r.json(), "access": tok, "refresh": r.cookies.get("refresh_token")}
    out["ids"].append(r.json()["id"])


reg("a", "Mariam TEST_Ui", "622123457")      # bienvenue + ajout e-mail
reg("b", "TEST_Del Bah", "622123458")         # suppression
reg("c", "Fanta TEST_Link", "622123459")      # rattachement + mot de passe provisoire
sec = DB.users.find_one({"email": "secretariat@keneya.gn"})
doc = DB.doctors.find_one({"user_id": str(DB.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"])})
wid = str(DB.users.insert_one({"email": f"patient-{uuid.uuid4().hex[:12]}@sans-email.guidoc", "name": "Fanta TESTWalkin", "phone": "+224622123459",
                               "role": "patient", "walk_in": True, "created_by": str(sec["_id"]), "managed_doctor_id": doc["id"], "token_version": 0,
                               "birth_date": "1991-02-03", "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id)
out["wid"] = wid
out["ids"].append(wid)
out["uas"] = S["uas"]
json.dump(out, open(OUT, "w"))
print(json.dumps({k: (v["user"]["id"] if isinstance(v, dict) else v) for k, v in out.items() if k not in ("uas",)}))
