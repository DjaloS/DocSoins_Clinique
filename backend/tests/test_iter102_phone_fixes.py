# Iteration 102 : vérification des corrections téléphone : reset e-mail efface le verrou phone:, forgot 429/403 (drapeau),
# mot de passe provisoire sans caractères ambigus, suppression compte téléphone sans e-mail exige SUPPRIMER, recherche après rattachement.
# Turnstile réel en aperçu : register/login téléphone en process (helpers iter101) ; le reste via l'URL publique.
import hashlib
import sys
import uuid
from datetime import datetime, timezone

import pytest
from bson import ObjectId

sys.path.insert(0, "/app/backend/tests")
from test_iter101_phone_auth import DB, inproc, pub, sec_token, S  # noqa: E402

PW = "TESTpass123"
C = {}
AMBIG = set("lIO01")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for uid in C.get("ids", []):
        DB.users.delete_one({"_id": ObjectId(uid)})
        DB.record_access_log.delete_many({"patient_id": uid})
        DB.record_shares.delete_many({"patient_id": uid})
        DB.notifications.delete_many({"user_id": uid})
        DB.password_reset_tokens.delete_many({"user_id": uid})
    for ua in S["uas"]:
        h = hashlib.sha256(f"127.0.0.1|{ua}".encode()).hexdigest()
        DB.phone_signups.delete_many({"device": {"$in": [h, f"forgot:{h}"]}})
    DB.login_attempts.delete_many({"email": {"$in": ["phone:+224622123461", "phone:+224622123462", "phone:+224622123463"]}})
    DB.app_settings.update_one({"_id": "global"}, {"$unset": {"phone_signup_enabled": ""}})


def reg(num, name):
    r, tok = inproc("/api/auth/phone/register", {"name": name, "phone": num, "country": "GN", "password": PW, "turnstile_token": "x"})
    assert r.status_code == 200, r.text
    C.setdefault("ids", []).append(r.json()["id"])
    return r.json(), tok


def login(num, pw=PW):
    return inproc("/api/auth/phone/login", {"phone": num, "country": "GN", "password": pw, "turnstile_token": "x"})


class TestFixes:
    # b) reset par e-mail après échecs de connexion téléphone -> verrou effacé
    def test_b_reset_clears_phone_lock(self):
        u, tok = reg("622123461", "TEST_Reset Camara")
        email = f"test_iter102_{uuid.uuid4().hex[:8]}@example.com"
        r = pub("POST", "/auth/email/add-code", tok, json={"email": email})
        assert r.status_code == 200, r.text
        DB.users.update_one({"_id": ObjectId(u["id"])}, {"$set": {"email_add.hash": hashlib.sha256(b"123456").hexdigest()}})
        r = pub("POST", "/auth/email/verify", tok, json={"code": "123456"})
        assert r.status_code == 200 and r.json()["email"] == email
        for _ in range(5):
            assert login("622123461", "WrongPass9")[0].status_code == 401
        assert login("622123461")[0].status_code == 429
        r = pub("POST", "/auth/forgot-password", json={"email": email})
        assert r.status_code == 200
        t = DB.password_reset_tokens.find_one({"user_id": u["id"], "used": False})
        assert t, "token missing"
        DB.password_reset_tokens.update_one({"_id": t["_id"]}, {"$set": {"token_hash": hashlib.sha256(b"TESTrawtoken102").hexdigest()}})
        r = pub("POST", "/auth/reset-password", json={"token": "TESTrawtoken102", "password": "NewTESTpass9!"})
        assert r.status_code == 200, r.text
        assert DB.login_attempts.count_documents({"email": "phone:+224622123461"}) == 0
        r, _ = login("622123461", "NewTESTpass9!")
        assert r.status_code == 200, r.text

    # c) /auth/phone/forgot : 11e demande -> 429 ; drapeau off -> 403
    def test_c_forgot_rate_and_flag(self):
        ua = f"TEST-UA-forgot-{uuid.uuid4().hex}"
        codes = [inproc("/api/auth/phone/forgot", {"phone": "622999001", "country": "GN"}, ua=ua)[0].status_code for _ in range(11)]
        assert codes[:10] == [200] * 10, codes
        assert codes[10] == 429, codes
        DB.app_settings.update_one({"_id": "global"}, {"$set": {"phone_signup_enabled": False}})
        try:
            assert pub("GET", "/config").json()["phone_signup_enabled"] is False
            r = pub("POST", "/auth/phone/forgot", json={"phone": "622999002", "country": "GN"})
            assert r.status_code == 403, r.text
        finally:
            DB.app_settings.update_one({"_id": "global"}, {"$unset": {"phone_signup_enabled": ""}})
        assert pub("GET", "/config").json()["phone_signup_enabled"] is True

    # d) + f) rattachement puis recherche -> linked ; mot de passe provisoire non ambigu, 8 caractères
    def test_df_link_and_temp_password(self):
        u, _ = reg("622123462", "Fanta TEST_Link102")
        sec = DB.users.find_one({"email": "secretariat@keneya.gn"})
        doc = DB.doctors.find_one({"user_id": str(DB.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"])})
        wid = str(DB.users.insert_one({"email": f"patient-{uuid.uuid4().hex[:12]}@sans-email.guidoc", "name": "Fanta TESTWalkin102", "phone": "+224622123462",
                                       "role": "patient", "walk_in": True, "created_by": str(sec["_id"]), "managed_doctor_id": doc["id"], "token_version": 0,
                                       "birth_date": "1991-02-03", "created_at": datetime.now(timezone.utc).isoformat()}).inserted_id)
        C["ids"].append(wid)
        st = sec_token()
        f = pub("GET", "/staff/online-account", st, params={"phone": "622123462", "country": "GN"})
        assert f.status_code == 200 and f.json()["linked"] is False
        r = pub("POST", "/staff/online-account/link", st, json={"account_id": u["id"], "patient_id": wid})
        assert r.status_code == 200, r.text
        f = pub("GET", "/staff/online-account", st, params={"phone": "622123462", "country": "GN"})
        assert f.status_code == 200 and f.json()["linked"] is True and f.json()["id"] == wid
        for _ in range(5):
            r = pub("POST", "/staff/online-account/temp-password", st, json={"account_id": wid})
            assert r.status_code == 200, r.text
            pw = r.json()["temp_password"]
            assert len(pw) == 8 and not (set(pw) & AMBIG), pw
        r, _ = login("622123462", pw)
        assert r.status_code == 200 and r.json()["must_change_password"] is True

    # e) suppression compte téléphone sans e-mail : sans SUPPRIMER -> 400, avec -> OK
    def test_e_delete_requires_supprimer(self):
        u, tok = reg("622123463", "TEST_Del102 Bah")
        r = pub("POST", "/account/deletion/confirm", tok, json={"password": PW})
        assert r.status_code == 400 and "SUPPRIMER" in r.text
        r = pub("POST", "/account/deletion/confirm", tok, json={"password": PW, "confirm": "supprimer"})
        assert r.status_code == 400
        r = pub("POST", "/account/deletion/confirm", tok, json={"password": PW, "confirm": "SUPPRIMER"})
        assert r.status_code == 200, r.text
