# Iteration 83 : visibilité annuaire (A), langues (B), historique d'envoi (D).
# Prérequis : `python tests/iter82_seed.py setup` (RDV COMPLETED avec documents pour TEST-doctor) -> /tmp/iter82_state.json
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest
import requests

sys.path.insert(0, "/app/backend/tests")
import iter75_ui_seed as S  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = S.db
PUBLIC_ID = "d6347612-2ebc-40d7-9ffa-14bc92d5a583"
LANGS = ["Anglais", "Arabe", "Français", "Guerzé (Kpèlè)", "Kissi", "Malinké", "Pular", "Soussou", "Toma (Loma)"]


def _sess(role):
    return S.sess(db.users.find_one({"email": S.TA.ACCOUNTS[role][0]}))


@pytest.fixture(scope="module")
def doc():
    return _sess("doctor")


@pytest.fixture(scope="module")
def sec():
    return _sess("secretary")


@pytest.fixture(scope="module")
def appt_id():
    return json.load(open("/tmp/iter82_state.json"))["done"]


def _has_schedule(d):
    return any((d.get("schedule") or {}).get("days", {}).get(str(i)) for i in range(7))


# --- A : visibilité ---
class TestVisibility:
    def test_list_only_complete_doctors(self):
        r = requests.get(f"{BASE}/api/doctors?limit=50")
        assert r.status_code == 200
        items = r.json()["items"]
        ids = [d["id"] for d in items]
        assert PUBLIC_ID in ids
        assert "d36bfcc8-afc4-466a-97b5-a54c490b3297" not in ids  # tarif 0
        for d in items:
            assert d.get("specialty") and d.get("district") and d.get("address") and d["consultation_fee_gnf"] > 0 and d.get("is_verified_by_admin")
            assert "languages" not in d
            assert not d.get("is_test")

    def test_list_with_q_keeps_schedule_rule(self):
        # q écrase-t-il le $or HAS_SCHEDULE ? on vérifie que tous les résultats ont des horaires
        for q in ("Diallo", "Dr"):
            items = requests.get(f"{BASE}/api/doctors", params={"q": q}).json()["items"]
            for d in items:
                assert _has_schedule(d), f"{d['id']} sans horaires listé avec q={q}"

    def test_search_medecin(self):
        r = requests.get(f"{BASE}/api/search", params={"q": "medecin"})
        assert r.status_code == 200
        txt = json.dumps(r.json())
        assert "TEST-doctor" not in txt and "d36bfcc8" not in txt
        assert "languages" not in txt

    def test_search_language_param_no_effect(self):
        a = requests.get(f"{BASE}/api/search", params={"q": "cardiologue"}).json()
        b = requests.get(f"{BASE}/api/search", params={"q": "cardiologue", "language": "Arabe", "lang": "Arabe"}).json()
        ida = [d["id"] for d in a.get("doctors", [])]
        idb = [d["id"] for d in b.get("doctors", [])]
        assert ida == idb
        assert requests.get(f"{BASE}/api/doctors", params={"languages": "Arabe"}).json()["total"] == requests.get(f"{BASE}/api/doctors").json()["total"]

    def test_visibility_me_test_doctor(self, doc):
        r = doc.get(f"{BASE}/api/doctors/visibility/me")
        assert r.status_code == 200
        v = r.json()
        assert v["visible"] is False and v["demo"] is False
        keys = {m["key"]: m for m in v["missing"]}
        assert "address" in keys and keys["address"]["link"] == "/medecin?v=cabinet&s=profil"
        assert "slots" in keys and keys["slots"]["link"] == "/medecin?v=cabinet&s=horaires"
        opt = {m["key"] for m in v["optional"]}
        assert {"photo", "phone"} <= opt
        assert "phone" not in keys

    def test_visibility_missing_district_specialty(self, doc):
        d0 = db.doctors.find_one({"id": "TEST-doctor"}, {"district": 1, "specialty": 1, "consultation_fee_gnf": 1})
        try:
            db.doctors.update_one({"id": "TEST-doctor"}, {"$set": {"district": "", "specialty": "", "consultation_fee_gnf": 0}})
            keys = {m["key"]: m["link"] for m in doc.get(f"{BASE}/api/doctors/visibility/me").json()["missing"]}
            assert keys.get("district") == "/medecin?v=cabinet&s=profil"
            assert keys.get("specialty") == "/medecin?v=cabinet&s=profil"
            assert keys.get("fee") == "/medecin?v=cabinet&s=tarifs"
        finally:
            db.doctors.update_one({"id": "TEST-doctor"}, {"$set": {k: d0.get(k) for k in ("district", "specialty", "consultation_fee_gnf")}})


# --- B : langues ---
class TestLanguages:
    def test_patch_sorts_languages(self, doc):
        me = doc.get(f"{BASE}/api/doctors/me").json()
        fields = ["name", "specialty", "secondary_specialties", "onmg_number", "address", "district", "phone", "languages", "bio", "consultation_fee_gnf"]
        body = {k: me.get(k) for k in fields}
        body["secondary_specialties"] = body["secondary_specialties"] or []
        orig_langs = me.get("languages") or []
        try:
            body["languages"] = ["Toma (Loma)", "Soussou", "arabe", "Anglais", "Français", "Baga", "Soussou", "Égyptien"]
            r = doc.patch(f"{BASE}/api/doctors/me", json=body)
            assert r.status_code == 200, r.text
            got = db.doctors.find_one({"id": "TEST-doctor"})["languages"]
            assert got == ["Anglais", "arabe", "Baga", "Égyptien", "Français", "Soussou", "Toma (Loma)"], got
        finally:
            body["languages"] = orig_langs
            doc.patch(f"{BASE}/api/doctors/me", json=body)
            db.doctors.update_one({"id": "TEST-doctor"}, {"$set": {"secondary_review": {}}})

    def test_public_detail_has_languages(self):
        d = requests.get(f"{BASE}/api/doctors/{PUBLIC_ID}").json()
        assert d["languages"] == ["Français", "Soussou"]
        assert d["specialty"] == "Cardiologue"


# --- D : historique d'envoi ---
class TestDeliveries:
    created = []

    def test_send_open_expire_resend(self, doc, appt_id):
        opt = doc.get(f"{BASE}/api/deliveries/appointment/{appt_id}").json()
        ids = [d["id"] for d in opt["documents"] if d["type"] != "receipt"]
        assert ids, opt
        r = doc.post(f"{BASE}/api/deliveries/appointment/{appt_id}", json={"documents": ids, "channels": ["portal"]})
        assert r.status_code == 200, r.text
        d1 = r.json()
        assert d1["open_status"] == "not_opened" and d1["opened_at"] is None
        # patient ouvre le lien (jeton connu injecté dans l'envoi créé par le test)
        tok, code = "TESTiter83tok" + d1["id"][:8], "123456"
        db.deliveries.update_one({"id": d1["id"]}, {"$set": {"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "code_hash": hashlib.sha256(code.encode()).hexdigest()}})
        assert requests.post(f"{BASE}/api/deliveries/shared/{tok}", json={"code": "000000"}).status_code == 400
        o = requests.post(f"{BASE}/api/deliveries/shared/{tok}", json={"code": code})
        assert o.status_code == 200, o.text
        h = {x["id"]: x for x in doc.get(f"{BASE}/api/deliveries/appointment/{appt_id}").json()["history"]}
        assert h[d1["id"]]["open_status"] == "opened" and h[d1["id"]]["opened_at"]
        # second envoi, expiré
        d2 = doc.post(f"{BASE}/api/deliveries/appointment/{appt_id}", json={"documents": ids, "channels": ["portal"]}).json()
        db.deliveries.update_one({"id": d2["id"]}, {"$set": {"expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
        h = {x["id"]: x for x in doc.get(f"{BASE}/api/deliveries/appointment/{appt_id}").json()["history"]}
        assert h[d2["id"]]["open_status"] == "expired"
        rs = doc.post(f"{BASE}/api/deliveries/{d2['id']}/resend")
        assert rs.status_code == 200, rs.text
        assert rs.json()["resent_of"] == d2["id"] and rs.json()["open_status"] == "not_opened"
        # expired link can't be opened
        tok2 = "TESTiter83exp" + d2["id"][:8]
        db.deliveries.update_one({"id": d2["id"]}, {"$set": {"token_hash": hashlib.sha256(tok2.encode()).hexdigest()}})
        assert requests.post(f"{BASE}/api/deliveries/shared/{tok2}", json={"code": "123456"}).status_code == 410
        json.dump({"opened": d1["id"], "expired": d2["id"], "resend": rs.json()["id"]}, open("/tmp/iter83_dl.json", "w"))

    def test_secretary_history_no_open_fields(self, sec, appt_id):
        opt = sec.get(f"{BASE}/api/deliveries/appointment/{appt_id}").json()
        rec = [d["id"] for d in opt["documents"]]
        assert all(d["type"] == "receipt" for d in opt["documents"])
        if rec:
            assert sec.post(f"{BASE}/api/deliveries/appointment/{appt_id}", json={"documents": rec, "channels": ["portal"]}).status_code == 200
        hist = sec.get(f"{BASE}/api/deliveries/appointment/{appt_id}").json()["history"]
        assert hist, "secrétaire : historique reçu attendu"
        for x in hist:
            assert "opened_at" not in x and "expires_at" not in x and "open_status" not in x
            assert all(d["type"] == "receipt" for d in x["documents"])
