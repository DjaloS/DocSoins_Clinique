# Iteration 90 : accord d'accès au dossier lors du RDV (en ligne / oral / walk-in) + annulations (patient, cabinet, lien /rdv/token).
# Pré-requis : `python tests/iter90_seed.py setup` (écrit /tmp/iter90.json) ; nettoyage : `python tests/iter90_seed.py cleanup`.
import hashlib
import json
import os
import secrets
from datetime import datetime, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]
BASE_URL = BASE_URL.rstrip("/")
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


def book(k, slot, consent=None):
    body = {"slot_id": D["slots"][slot], "mode": "IN_PERSON", "reason": "TEST"}
    if consent is not None:
        body["record_consent"] = consent
    r = sess(k).post(f"{BASE_URL}/api/appointments/book", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def state(k):
    r = sess(k).get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": DID})
    assert r.status_code == 200, r.text
    return r.json()


def appt(aid):
    return DB.appointments.find_one({"id": aid}, {"_id": 0})


class TestConsent:
    # Cas 1 : pas de dossier -> pas de case, aucun accord stocké
    def test_no_record(self):
        st = state("norec")
        assert st["show"] is False and st["has_record"] is False
        a = book("norec", "tom0", True)
        assert "record_consent" not in appt(a["id"])

    # Cas 2 : dossier + pas d'accès -> case cochée ; accord stocké kind=appointment ; RDV futur reste limité
    def test_record_default_checked(self):
        st = state("rec")
        assert st == {"has_record": True, "has_access": False, "show": True, "default_checked": True}
        a = book("rec", "tom1", True)
        rc = appt(a["id"])["record_consent"]
        assert rc["kind"] == "appointment" and rc["by_id"] == uid("rec") and rc["at"]
        r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('rec')}")
        assert r.status_code == 200 and r.json()["access"] == "limited", r.text
        assert not DB.record_shares.find_one({"patient_id": uid("rec"), "doctor_id": DID, "active": True})

    # Cas 3 : médecin avec accès -> pas de case
    def test_already_shared(self):
        st = state("shared")
        assert st["show"] is False and st["has_access"] is True

    # Cas 4 : accès retiré -> case décochée
    def test_revoked_unchecked(self):
        r = sess("revoked").delete(f"{BASE_URL}/api/care/shares/{DID}")
        assert r.status_code == 200, r.text
        st = state("revoked")
        assert st["show"] is True and st["default_checked"] is False

    # Jour J : RDV du jour avec accord -> accès complet à l'ouverture, journal + notification
    def test_today_opens_access(self):
        a = book("today", "today0", True)
        assert appt(a["id"])["record_consent"]["kind"] == "appointment"
        r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('today')}")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["access"] == "full" and j["access_basis"] == "appointment", j
        sh = DB.record_shares.find_one({"patient_id": uid("today"), "doctor_id": DID})
        assert sh["active"] is True and sh["basis"] == "appointment"
        dm = f"{TODAY[8:10]}/{TODAY[5:7]}"
        log = DB.record_access_log.find_one({"patient_id": uid("today"), "basis": "appointment", "what": "Accès complet ouvert"})
        assert log and log["reason"] == f"rendez-vous du {dm}", log
        assert appt(a["id"])["record_consent"].get("applied") is True
        n = DB.notifications.find_one({"user_id": uid("today"), "title": "Accès à votre dossier"})
        assert n and "rendez-vous" in n["body"]
        # historique côté patient
        items = sess("today").get(f"{BASE_URL}/api/care/access-log").json()["items"]
        assert any(i.get("reason") == f"rendez-vous du {dm}" for i in items)
        # consent-state ensuite : accès actif -> pas de case
        assert state("today")["show"] is False

    # RDV annulé avant -> pas d'accès
    def test_cancelled_no_access(self):
        a = book("cancelled", "today1", True)
        r = sess("cancelled").post(f"{BASE_URL}/api/appointments/{a['id']}/cancel", json={})
        assert r.status_code == 200, r.text
        r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('cancelled')}")
        assert r.status_code == 403, r.text
        assert not DB.record_shares.find_one({"patient_id": uid("cancelled"), "doctor_id": DID, "active": True})

    # Accord oral par la secrétaire (staff-book) : by_name / at stockés
    def test_staff_book_oral(self):
        s = sess("secretary")
        r = s.post(f"{BASE_URL}/api/appointments/staff-book", json={"slot_id": D["slots"]["tom2"], "patient_id": uid("oral"), "mode": "IN_PERSON", "oral_consent": True})
        assert r.status_code == 200, r.text
        rc = appt(r.json()["id"])["record_consent"]
        assert rc["kind"] == "oral" and rc["by_name"] == "TEST-Iter Secretaire" and rc["by_role"] == "secretary" and rc["at"]

    # La secrétaire doit pouvoir lire consent-state (sinon la case n'apparaît jamais dans StaffBookingDialog / WalkInDialog)
    def test_secretary_consent_state(self):
        r = sess("secretary").get(f"{BASE_URL}/api/care/consent-state", params={"doctor_id": DID, "patient_id": uid("rec")})
        assert r.status_code == 200, r.text
        assert "default_checked" not in r.json()

    # Walk-in accord oral : accès immédiat, basis oral
    def test_walkin_oral(self):
        s = sess("secretary")
        r = s.post(f"{BASE_URL}/api/walkin/oral", json={"patient_id": uid("walkin"), "doctor_id": DID, "oral_consent": True})
        assert r.status_code == 200, r.text
        sh = DB.record_shares.find_one({"patient_id": uid("walkin"), "doctor_id": DID})
        assert sh["active"] and sh["basis"] == "oral" and sh["reason"] == "accord oral"
        r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('walkin')}")
        assert r.json()["access"] == "full" and r.json()["access_basis"] == "oral"
        r2 = s.post(f"{BASE_URL}/api/walkin/oral", json={"patient_id": uid("walkin"), "doctor_id": DID, "oral_consent": True})
        assert r2.status_code == 400
        r3 = s.post(f"{BASE_URL}/api/walkin/oral", json={"patient_id": uid("oral"), "doctor_id": DID, "oral_consent": False})
        assert r3.status_code == 400

    # Secrétaire : jamais de contenu médical
    def test_secretary_no_records(self):
        r = sess("secretary").get(f"{BASE_URL}/api/records/{uid('today')}")
        assert r.status_code == 403


class TestCancel:
    # Annulation patient < 2 h : permise, motif facultatif, créneau libéré, cancel_late
    def test_patient_cancel_late(self):
        a = book("cancel", "today2")
        doc = appt(a["id"])
        assert doc.get("manage_token_hash") and "manage_token_hash" not in a and "_manage_token" not in a
        r = sess("cancel").post(f"{BASE_URL}/api/appointments/{a['id']}/cancel", json={"reason": "TEST empêchement"})
        assert r.status_code == 200, r.text
        doc = appt(a["id"])
        assert doc["status"] == "CANCELLED" and doc["cancel_late"] is True and doc["cancel_reason"] == "TEST empêchement"
        assert DB.slots.find_one({"id": D["slots"]["today2"]})["is_booked"] is False

    def test_patient_cancel_no_reason_not_late(self):
        a = book("cancel", "d3_0")
        r = sess("cancel").post(f"{BASE_URL}/api/appointments/{a['id']}/cancel")
        assert r.status_code == 200, r.text
        doc = appt(a["id"])
        assert doc["status"] == "CANCELLED" and doc["cancel_late"] is False and doc["cancel_reason"] is None

    # Confirmation de réservation : la notification doit pointer vers /rdv/{token}
    def test_booking_notification_has_manage_link(self):
        book("cancel", "d3_1")
        import time
        time.sleep(2)
        n = list(DB.notifications.find({"user_id": uid("cancel"), "title": "Votre rendez-vous"}, {"_id": 0, "link": 1}))
        assert n, "aucune notification de confirmation"
        assert any("/rdv/" in (x.get("link") or "") for x in n), n

    # Annulation par le cabinet
    def test_staff_cancel(self):
        a = book("cancel", "tom3")
        s = sess("secretary")
        r0 = s.post(f"{BASE_URL}/api/appointments/{a['id']}/staff-cancel", json={"reason": ""})
        assert r0.status_code == 400
        r1 = s.post(f"{BASE_URL}/api/appointments/{a['id']}/staff-cancel", json={"reason": "Pas un motif"})
        assert r1.status_code == 400
        r = s.post(f"{BASE_URL}/api/appointments/{a['id']}/staff-cancel", json={"reason": "Urgence", "detail": "TEST"})
        assert r.status_code == 200 and r.json()["status"] == "CANCELLED", r.text
        doc = appt(a["id"])
        assert doc["cancelled_by"] == "secretary" and doc["cancel_reason"] == "Urgence : TEST"
        assert DB.slots.find_one({"id": D["slots"]["tom3"]})["is_booked"] is False
        import time
        time.sleep(2)
        n = DB.notifications.find_one({"user_id": uid("cancel"), "link": {"$regex": f"/medecin/{DID}$"}})
        assert n, "notification Choisir un autre créneau absente"

    def test_staff_cancel_missing_reason_field(self):
        a = book("cancel", "tom4")
        r = sess("doctor").post(f"{BASE_URL}/api/appointments/{a['id']}/staff-cancel", json={})
        assert r.status_code in (400, 422)
        r = sess("doctor").post(f"{BASE_URL}/api/appointments/{a['id']}/staff-cancel", json={"reason": "Cabinet fermé"})
        assert r.status_code == 200
        assert appt(a["id"])["cancelled_by"] == "doctor"

    # Lien /rdv/{token}
    def test_manage_token_cancel(self):
        a = book("cancel", "tom5")
        tok = secrets.token_urlsafe(24)
        DB.appointments.update_one({"id": a["id"]}, {"$set": {"manage_token_hash": hashlib.sha256(tok.encode()).hexdigest()}})
        g = requests.get(f"{BASE_URL}/api/followup/manage/{tok}")
        assert g.status_code == 200 and g.json()["cancel_block"] is None, g.text
        r = requests.post(f"{BASE_URL}/api/followup/manage/{tok}/cancel")
        assert r.status_code == 200, r.text
        assert appt(a["id"])["status"] == "CANCELLED" and appt(a["id"])["cancelled_by"] == "patient_sms"
        assert DB.slots.find_one({"id": D["slots"]["tom5"]})["is_booked"] is False
        assert requests.get(f"{BASE_URL}/api/followup/manage/badtoken").status_code == 404

    def test_patient_history(self):
        r = sess("doctor").get(f"{BASE_URL}/api/appointments/patient-history/{uid('cancel')}")
        assert r.status_code == 200 and r.json() == {"late_cancellations": 1, "no_shows": 0}, r.text
        r = sess("secretary").get(f"{BASE_URL}/api/appointments/patient-history/{uid('cancel')}")
        assert r.status_code == 200 and r.json()["late_cancellations"] == 1
        assert sess("cancel").get(f"{BASE_URL}/api/appointments/patient-history/{uid('cancel')}").status_code == 403

    def test_mine_can_cancel_within_48h(self):
        a = book("cancel", "tom6")
        items = sess("cancel").get(f"{BASE_URL}/api/appointments/mine", params={"scope": "upcoming"}).json()["items"]
        it = next(i for i in items if i["id"] == a["id"])
        assert it["can_cancel"] is True and it["cancel_block_reason"] is None


class TestRefundSetting:
    def test_refund_deadline(self):
        s = sess("doctor")
        me = s.get(f"{BASE_URL}/api/doctors/me").json()
        keys = ("name", "specialty", "secondary_specialties", "onmg_number", "address", "district", "city", "phone", "languages", "bio", "consultation_fee_gnf")
        body = {k: me.get(k) for k in keys if me.get(k) is not None}
        r = s.patch(f"{BASE_URL}/api/doctors/me", json={**body, "refund_deadline_hours": 7})
        assert r.status_code == 400
        r = s.patch(f"{BASE_URL}/api/doctors/me", json={**body, "refund_deadline_hours": 48})
        assert r.status_code == 200, r.text
        d = DB.doctors.find_one({"id": DID})
        assert d["refund_deadline_hours"] == 48 and d["consultation_fee_gnf"] == 150000 and d["address"] == "TEST rue 90" and d.get("schedule")


class TestRevokeBeforeDay:
    # Retrait de l'accès après la réservation (avant le jour J) : l'accord en attente ne doit pas rouvrir l'accès le jour J
    def test_revoke_cancels_pending_consent(self):
        a = book("future", "tom7", True)
        assert appt(a["id"]).get("record_consent")
        p = sess("future")
        assert p.post(f"{BASE_URL}/api/care/shares", json={"doctor_id": DID}).status_code == 200
        assert p.delete(f"{BASE_URL}/api/care/shares/{DID}").status_code == 200
        orig = appt(a["id"])["date"]
        DB.appointments.update_one({"id": a["id"]}, {"$set": {"date": TODAY}})  # simule le jour J
        try:
            r = sess("doctor").get(f"{BASE_URL}/api/records/{uid('future')}")
            assert r.status_code == 200 and r.json()["access"] == "limited", f"accès rouvert après retrait : {r.json().get('access')} / {r.json().get('access_basis')}"
        finally:
            DB.appointments.update_one({"id": a["id"]}, {"$set": {"date": orig}})
