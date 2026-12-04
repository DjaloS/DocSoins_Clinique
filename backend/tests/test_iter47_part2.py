# Iteration 47 — Part 2: doctor profile/photo/visibility, directory, KYB, e-mail reminder, reports verify/document, drug import (CSV + BDPM)
import io
import json
import os
import subprocess
import uuid

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].rstrip("/")
DOC_ID = "d6347612-2ebc-40d7-9ffa-14bc92d5a583"
REPORT_ID = "2ac7b787-450b-407d-8193-8b1f0ff58af3"

subprocess.run(["python", "/app/backend/tests/mint_tokens.py"], check=True, cwd="/app/backend")
TOK = json.load(open("/tmp/tokens.json"))
mdb = MongoClient("mongodb://localhost:27017")["keneya_sante_guinee"]


def S(role):
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {TOK[role]}"
    return s


# --- Doctor visibility / profile ---
class TestDoctorProfile:
    def test_visibility_me(self):
        r = S("doctor").get(f"{BASE_URL}/api/doctors/visibility/me")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["visible"] is True and d["missing"] == []

    def test_my_profile(self):
        r = S("doctor").get(f"{BASE_URL}/api/doctors/me")
        assert r.status_code == 200
        d = r.json()
        assert d["id"] == DOC_ID and "signature_png" not in d and "_id" not in d

    def test_patch_profile_roundtrip(self):
        s = S("doctor")
        orig = s.get(f"{BASE_URL}/api/doctors/me").json()
        body = {k: orig.get(k) for k in ("name", "specialty", "onmg_number", "address", "district", "phone", "bio")}
        body["languages"] = orig.get("languages") or []
        body["consultation_fee_gnf"] = orig.get("consultation_fee_gnf") or 0
        try:
            r = s.patch(f"{BASE_URL}/api/doctors/me", json={**body, "bio": "TEST_bio"})
            assert r.status_code == 200, r.text
            assert r.json()["bio"] == "TEST_bio"
            assert s.get(f"{BASE_URL}/api/doctors/me").json()["bio"] == "TEST_bio"
        finally:
            r2 = s.patch(f"{BASE_URL}/api/doctors/me", json=body)
            assert r2.status_code == 200
            assert r2.json()["bio"] == orig.get("bio")

    def test_patch_profile_validation(self):
        r = S("doctor").patch(f"{BASE_URL}/api/doctors/me", json={"name": "X", "specialty": "Cardiologie", "consultation_fee_gnf": -5})
        assert r.status_code == 422


# --- Photo upload ---
class TestPhoto:
    def _jpg(self):
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (64, 64), (200, 30, 30)).save(b, "JPEG")
        return b.getvalue()

    def test_upload_get_delete(self):
        s = S("doctor")
        r = s.post(f"{BASE_URL}/api/doctors/me/photo", files={"file": ("p.jpg", self._jpg(), "image/jpeg")})
        assert r.status_code == 200, r.text
        url = r.json()["photo_url"]
        assert url.startswith(f"/api/doctors/{DOC_ID}/photo")
        g = requests.get(f"{BASE_URL}{url}")
        assert g.status_code == 200 and g.headers["content-type"].startswith("image/") and len(g.content) > 100
        assert s.get(f"{BASE_URL}/api/doctors/me").json()["photo_url"] == url
        d = s.delete(f"{BASE_URL}/api/doctors/me/photo")
        assert d.status_code == 200 and d.json()["photo_url"] is None
        assert requests.get(f"{BASE_URL}/api/doctors/{DOC_ID}/photo").status_code == 404
        assert s.get(f"{BASE_URL}/api/doctors/me").json()["photo_url"] is None

    def test_upload_bad_type(self):
        r = S("doctor").post(f"{BASE_URL}/api/doctors/me/photo", files={"file": ("a.gif", b"GIF89a", "image/gif")})
        assert r.status_code == 400

    def test_upload_requires_doctor(self):
        r = S("patient").post(f"{BASE_URL}/api/doctors/me/photo", files={"file": ("p.jpg", self._jpg(), "image/jpeg")})
        assert r.status_code == 403


# --- Public directory ---
class TestDirectory:
    def test_list_contains_aminata(self):
        r = requests.get(f"{BASE_URL}/api/doctors", params={"limit": 50})
        assert r.status_code == 200
        ids = [d["id"] for d in r.json()["items"]]
        assert DOC_ID in ids

    def test_filter_no_results(self):
        r = requests.get(f"{BASE_URL}/api/doctors", params={"q": "zzzznotadoctor"})
        assert r.status_code == 200 and r.json()["items"] == [] and r.json()["total"] == 0

    def test_get_public_doctor(self):
        r = requests.get(f"{BASE_URL}/api/doctors/{DOC_ID}")
        assert r.status_code == 200 and r.json()["consultation_fee_gnf"] > 0


# --- Admin KYB ---
class TestKyb:
    def test_kyb_list(self):
        r = S("admin").get(f"{BASE_URL}/api/admin/kyb")
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        me = next(d for d in items if d["id"] == DOC_ID)
        assert me["visibility"] == "VISIBLE" and me["kyb_status"] == "VALIDATED" and me["missing"] == []
        assert all(d["visibility"] in ("PENDING", "INCOMPLETE", "VISIBLE") for d in items)

    def test_kyb_forbidden_for_doctor(self):
        assert S("doctor").get(f"{BASE_URL}/api/admin/kyb").status_code == 403


# --- Booking + e-mail reminder ---
class TestReminder:
    def test_book_remind_cancel(self):
        slots = requests.get(f"{BASE_URL}/api/slots", params={"doctor_id": DOC_ID}).json()["items"]
        assert slots, "no free slot"
        p = S("patient")
        r = p.post(f"{BASE_URL}/api/appointments/book", json={"slot_id": slots[-1]["id"], "reason": "TEST_rappel"})
        assert r.status_code == 200, r.text
        appt = r.json()
        try:
            items = S("doctor").get(f"{BASE_URL}/api/appointments/doctor", params={"date": appt["date"]}).json()["items"]
            mine = next(a for a in items if a["id"] == appt["id"])
            assert mine["patient_has_email"] is True and mine["reason"] == "TEST_rappel"
            rr = S("doctor").post(f"{BASE_URL}/api/appointments/{appt['id']}/remind")
            assert rr.status_code == 200, rr.text
            print("remind status:", rr.json())
            assert rr.json()["status"] in ("sent", "failed")
        finally:
            c = p.post(f"{BASE_URL}/api/appointments/{appt['id']}/cancel")
            print("cancel", c.status_code, c.text[:120])
            mdb.slots.update_one({"id": appt["slot_id"]}, {"$set": {"is_booked": False}})
            mdb.appointments.delete_one({"id": appt["id"]})
            mdb.notifications.delete_many({"body": {"$regex": "TEST_rappel"}})

    def test_remind_no_email_400(self):
        aid = "TEST_" + uuid.uuid4().hex
        mdb.appointments.insert_one({"id": aid, "doctor_id": DOC_ID, "patient_id": "000000000000000000000000", "date": "2026-12-30",
                                     "start_time": "09:00", "status": "CONFIRMED", "doctor_name": "Dr Test"})
        try:
            r = S("doctor").post(f"{BASE_URL}/api/appointments/{aid}/remind")
            assert r.status_code == 400 and "e-mail" in r.json()["detail"]
        finally:
            mdb.appointments.delete_one({"id": aid})

    def test_remind_404(self):
        assert S("doctor").post(f"{BASE_URL}/api/appointments/nope/remind").status_code == 404


# --- Reports verify + document ---
class TestReports:
    def test_verify_invalid(self):
        assert requests.get(f"{BASE_URL}/api/reports/verify/xyz").status_code == 400
        assert requests.get(f"{BASE_URL}/api/reports/verify/ZZZZZZZZ").status_code == 400

    def test_verify_unknown(self):
        assert requests.get(f"{BASE_URL}/api/reports/verify/00000000").status_code == 404

    def test_document_and_verify_known(self):
        r = S("doctor").get(f"{BASE_URL}/api/reports/{REPORT_ID}/document")
        assert r.status_code == 200, r.text
        d = r.json()
        for k in ("verify_code", "clinic", "rx_items", "doctor", "patient", "validated_at"):
            assert k in d
        assert len(d["verify_code"]) == 8
        for k in ("address", "phone", "onmg_number"):
            assert k in d["doctor"], d["doctor"].keys()
        print("doctor keys:", list(d["doctor"].keys()), "patient:", d["patient"])
        v = requests.get(f"{BASE_URL}/api/reports/verify/{d['verify_code']}")
        assert v.status_code == 200 and v.json()["valid"] is True


# --- Drug import CSV + BDPM ---
class TestDrugImport:
    def teardown_class(cls):
        mdb.drug_catalog.delete_many({"$or": [{"source": "BDPM (ANSM)", "dci": "amoxicilline"}, {"source": "TEST_src"}]})

    def test_csv_new_columns(self):
        csv = "dci;nom_commercial;forme;dosage;voie;presentation;boite;dose_ref_mg_kg_jour;source\nTEST_dci;TestBrand;comprimé;500 mg;orale;boîte de 16 comprimés;16;;TEST_src\nTEST_dci2;;gélule;1 g;orale;boîte de 12 gélules;;;TEST_src\n"
        r = S("admin").post(f"{BASE_URL}/api/drugs/import", files={"file": ("m.csv", csv.encode(), "text/csv")}, data={"mode": "append"})
        assert r.status_code == 200, r.text
        assert r.json()["added"] + r.json()["updated"] == 2
        rows = {x["dci"]: x for x in mdb.drug_catalog.find({"source": "TEST_src"})}
        assert rows["TEST_dci"]["box_size"] == 16 and rows["TEST_dci"]["presentation"] == "boîte de 16 comprimés"
        assert rows["TEST_dci2"]["box_size"] == 12

    def test_bdpm(self):
        cis = "60000001\tAMOXICILLINE TEST 1 g, comprimé\tcomprimé\torale\tAutorisation active\tProcédure nationale\tCommercialisée\n"
        cip = "60000001\t1234567\tplaquette(s) aluminium de 12 comprimé(s)\n"
        r = S("admin").post(f"{BASE_URL}/api/drugs/import", files={"file": ("CIS_bdpm.txt", cis.encode("latin-1"), "text/plain"),
                                                                   "presentations": ("CIS_CIP_bdpm.txt", cip.encode(), "text/plain")}, data={"mode": "append"})
        assert r.status_code == 200, r.text
        row = mdb.drug_catalog.find_one({"source": "BDPM (ANSM)", "cis": "60000001"})
        assert row and row["dci"] == "amoxicilline" and row["brand"] == "Amoxicilline Test"
        assert row["strength"] == "1 g" and row["box_size"] == 12 and row["route"] == "orale"

    def test_import_forbidden_doctor(self):
        r = S("doctor").post(f"{BASE_URL}/api/drugs/import", files={"file": ("m.csv", b"dci\nx\n", "text/csv")})
        assert r.status_code == 403
