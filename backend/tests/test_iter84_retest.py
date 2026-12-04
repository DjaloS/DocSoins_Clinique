# Iteration 84 : retest des corrections iter83 (q + $and HAS_SCHEDULE, regex \S, strip PATCH /doctors/me, langues [] à l'inscription pro).
import os
import sys
import uuid

import pytest
import requests

sys.path.insert(0, "/app/backend/tests")
import iter75_ui_seed as S  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = S.db
PUBLIC_ID = "d6347612-2ebc-40d7-9ffa-14bc92d5a583"
TOKEN = "Zqxw" + uuid.uuid4().hex[:6]
FIELDS = ["name", "specialty", "secondary_specialties", "onmg_number", "address", "district", "phone", "languages", "bio", "consultation_fee_gnf"]


@pytest.fixture(scope="module")
def doc():
    return S.sess(db.users.find_one({"email": S.TA.ACCOUNTS["doctor"][0]}))


@pytest.fixture
def tmp_doctor():
    """Médecin temporaire complet SAUF horaires (supprimé par id)."""
    did = "TEST_iter84-" + uuid.uuid4().hex[:8]
    db.doctors.insert_one({"id": did, "name": f"Dr TEST_ {TOKEN}", "specialty": "Cardiologue", "district": "Kaloum",
                           "address": "Rue TEST", "consultation_fee_gnf": 100000, "is_verified_by_admin": True,
                           "status": "ACTIVE", "schedule": None, "languages": []})
    yield did
    db.doctors.delete_one({"id": did})


def _ids(**params):
    r = requests.get(f"{BASE}/api/doctors", params=params)
    assert r.status_code == 200, r.text
    return [d["id"] for d in r.json()["items"]], r.json()["total"]


class TestListQuery:
    def test_q_without_schedule_hidden_then_visible(self, tmp_doctor):
        ids, total = _ids(q=TOKEN)
        assert tmp_doctor not in ids and total == 0, "q ignore la règle horaires"
        db.doctors.update_one({"id": tmp_doctor}, {"$set": {"schedule": {"days": {"1": [{"start": "09:00", "end": "12:00"}]}}}})
        ids, total = _ids(q=TOKEN)
        assert tmp_doctor in ids and total == 1

    @pytest.mark.parametrize("field", ["address", "district", "specialty"])
    def test_whitespace_field_hidden(self, tmp_doctor, field):
        db.doctors.update_one({"id": tmp_doctor}, {"$set": {"schedule": {"days": {"1": [{"start": "09:00", "end": "12:00"}]}}, field: "   "}})
        assert tmp_doctor not in _ids(q=TOKEN)[0]
        assert tmp_doctor not in _ids(limit=50)[0]
        assert requests.get(f"{BASE}/api/doctors/{tmp_doctor}").status_code == 404

    def test_public_doctor_still_listed_with_q(self):
        ids, _ = _ids(q="Diallo")
        assert PUBLIC_ID in ids
        assert PUBLIC_ID in _ids()[0]
        assert requests.get(f"{BASE}/api/doctors/{PUBLIC_ID}").json()["languages"] == ["Français", "Soussou"]


class TestPatchStrip:
    def test_strip_and_whitespace_address_missing(self, doc):
        me = doc.get(f"{BASE}/api/doctors/me").json()
        snap = db.doctors.find_one({"id": "TEST-doctor"})
        orig = {k: snap.get(k) for k in FIELDS}
        body = dict({k: me.get(k) for k in FIELDS}, secondary_specialties=orig["secondary_specialties"] or [], languages=orig["languages"] or [])
        try:
            body.update(address="    ", district="  Kaloum  ", bio="  hello  ", phone="  ")
            r = doc.patch(f"{BASE}/api/doctors/me", json=body)
            assert r.status_code == 200, r.text
            stored = db.doctors.find_one({"id": "TEST-doctor"})
            assert stored["address"] == "" and stored["district"] == "Kaloum" and stored["bio"] == "hello" and stored["phone"] == ""
            keys = {m["key"] for m in doc.get(f"{BASE}/api/doctors/visibility/me").json()["missing"]}
            assert "address" in keys
        finally:
            db.doctors.update_one({"id": "TEST-doctor"}, {"$set": {**{k: orig[k] for k in FIELDS}, "secondary_review": {}}})
            back = db.doctors.find_one({"id": "TEST-doctor"})
            assert all(back.get(k) == orig[k] for k in FIELDS)
