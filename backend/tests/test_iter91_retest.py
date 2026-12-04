# Iteration 91 : retest ciblé des 3 bugs de l'itération 90 (consent-state secrétaire, lien /rdv/{token}, retrait avant jour J).
# Pré-requis : `python tests/iter90_seed.py setup` ; nettoyage : `python tests/iter90_seed.py cleanup`.
import hashlib
import json
import os
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
D = json.load(open("/tmp/iter90.json"))
DID = D["did"]
TODAY = datetime.now(timezone.utc).date().isoformat()


def sess(key):
    s = requests.Session()
    s.cookies.set("access_token", D[key]["access_token"])
    s.cookies.set("refresh_token", D[key]["refresh_token"])
    return s


def uid(k):
    return D[k]["uid"]


def appt(aid):
    return DB.appointments.find_one({"id": aid}, {"_id": 0})


def book(k, slot, consent=None):
    body = {"slot_id": D["slots"][slot], "mode": "IN_PERSON", "reason": "TEST"}
    if consent is not None:
        body["record_consent"] = consent
    r = sess(k).post(f"{BASE_URL}/api/appointments/book", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def manage_link(user_key, before):
    time.sleep(2.5)
    ns = list(DB.notifications.find({"user_id": uid(user_key), "title": "Votre rendez-vous"}, {"_id": 0}))
    new = [n for n in ns if (n.get("created_at") or "") >= before] or ns
    return [n.get("link") or "" for n in new]


# Bug 1 : consent-state accessible à la secrétaire, rien d'autre
class TestSecretaryConsentState:
    def test_secretary_200_no_medical(self):
        r = sess("secretary").get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": DID, "patient_id": uid("rec")})
        assert r.status_code == 200, r.text
        assert r.json() == {"has_record": True, "has_access": False, "show": True}

    def test_secretary_shared_patient_hidden(self):
        r = sess("secretary").get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": DID, "patient_id": uid("shared")})
        assert r.status_code == 200 and r.json()["show"] is False

    def test_secretary_missing_patient_400(self):
        r = sess("secretary").get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": DID})
        assert r.status_code == 400

    def test_secretary_other_doctor_denied(self):
        r = sess("secretary").get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": "TEST-other", "patient_id": uid("rec")})
        assert r.status_code in (403, 404), r.text

    def test_secretary_other_medical_routes_403(self):
        s = sess("secretary")
        for path in ("/api/care/shares", "/api/care/access-log", f"/api/records/{uid('rec')}", "/api/care/consent-state/x",
                     "/api/care/consent-stateX"):
            r = s.get(f"{BASE_URL}{path}", params={"doctor_id": DID, "patient_id": uid("rec")})
            assert r.status_code in (403, 404, 405), f"{path} -> {r.status_code}"
            if path.startswith("/api/records") or path in ("/api/care/shares", "/api/care/access-log"):
                assert r.status_code == 403, f"{path} -> {r.status_code}"


# Bug 2 : lien /rdv/{token} dans la confirmation
class TestManageLink:
    def test_book_notification_link(self):
        before = datetime.now(timezone.utc).isoformat()
        a = book("cancel", "d3_1")
        links = manage_link("cancel", before)
        assert any("/rdv/" in link for link in links), links
        tok = next(link for link in links if "/rdv/" in link).rsplit("/rdv/", 1)[1]
        assert hashlib.sha256(tok.encode()).hexdigest() == appt(a["id"])["manage_token_hash"]
        assert "_manage_token" not in a and "manage_token_hash" not in a
        assert "_manage_token" not in appt(a["id"])
        g = requests.get(f"{BASE_URL}/api/followup/manage/{tok}")
        assert g.status_code == 200, g.text
        open("/tmp/iter91_tok.txt", "w").write(tok + "\n" + a["id"])

    def test_staff_book_notification_link(self):
        before = datetime.now(timezone.utc).isoformat()
        r = sess("secretary").post(f"{BASE_URL}/api/appointments/staff-book",
                                   json={"slot_id": D["slots"]["tom2"], "patient_id": uid("oral"), "mode": "IN_PERSON"})
        assert r.status_code == 200, r.text
        links = manage_link("oral", before)
        assert any("/rdv/" in link for link in links), links
        tok = next(link for link in links if "/rdv/" in link).rsplit("/rdv/", 1)[1]
        assert hashlib.sha256(tok.encode()).hexdigest() == appt(r.json()["id"])["manage_token_hash"]
        c = requests.post(f"{BASE_URL}/api/followup/manage/{tok}/cancel")
        assert c.status_code == 200, c.text
        assert appt(r.json()["id"])["status"] == "CANCELLED"
        assert DB.slots.find_one({"id": D["slots"]["tom2"]})["is_booked"] is False

    def test_email_log_has_entry(self):
        h = hashlib.sha256(D["cancel"]["email"].lower().encode()).hexdigest()
        logs = list(DB.email_log.find({"to_hash": h}, {"_id": 0}))
        print("email_log sample:", logs[-1] if logs else None)
        assert logs, "aucun email_log"


# Bug 3 : retrait de l'accès avant le jour J
class TestRevokeBeforeDay:
    def _simulate_day(self, aid):
        orig = appt(aid)["date"]
        DB.appointments.update_one({"id": aid}, {"$set": {"date": TODAY}})
        return orig

    def test_share_then_revoke(self):
        a = book("future", "tom7", True)
        p = sess("future")
        assert p.post(f"{BASE_URL}/api/care/shares", json={"doctor_id": DID}).status_code == 200
        assert p.delete(f"{BASE_URL}/api/care/shares/{DID}").status_code == 200
        rc = appt(a["id"])["record_consent"]
        assert rc.get("applied") is True and rc.get("withdrawn_at"), rc
        orig = self._simulate_day(a["id"])
        try:
            r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('future')}")
            assert r.status_code == 200 and r.json()["access"] == "limited", r.text[:300]
            assert not DB.record_shares.find_one({"patient_id": uid("future"), "doctor_id": DID, "active": True})
        finally:
            DB.appointments.update_one({"id": a["id"]}, {"$set": {"date": orig}})

    def test_revoke_pending_only(self):
        # aucun partage actif, seulement un accord en attente
        a = book("walkin", "tom9", True)
        r = sess("walkin").delete(f"{BASE_URL}/api/care/shares/{DID}")
        print("pending-only DELETE:", r.status_code)
        rc = appt(a["id"])["record_consent"]
        print("record_consent after pending-only revoke:", rc)
        assert rc.get("applied") is True and rc.get("withdrawn_at")
        orig = self._simulate_day(a["id"])
        try:
            r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('walkin')}")
            print("doctor records walkin:", r.status_code, r.text[:150])
            assert not (r.status_code == 200 and r.json().get("access") == "full")
        finally:
            DB.appointments.update_one({"id": a["id"]}, {"$set": {"date": orig}})

    def test_new_consent_reopens(self):
        st = sess("future").get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": DID}).json()
        assert st["show"] is True and st["default_checked"] is False, st
        a = book("future", "tom8", True)
        rc = appt(a["id"])["record_consent"]
        assert rc.get("applied") is not True and not rc.get("withdrawn_at"), rc
        orig = self._simulate_day(a["id"])
        try:
            r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('future')}")
            assert r.status_code == 200 and r.json()["access"] == "full" and r.json()["access_basis"] == "appointment", r.text[:300]
            assert appt(a["id"])["record_consent"]["applied"] is True
            logs = DB.record_access_log.count_documents({"patient_id": uid("future"), "basis": "appointment", "what": "Accès complet ouvert"})
            assert logs == 1, logs
        finally:
            DB.appointments.update_one({"id": a["id"]}, {"$set": {"date": orig}})
