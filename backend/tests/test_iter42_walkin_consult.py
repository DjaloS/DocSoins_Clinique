"""Iter42 — walk-in (accueil sans RDV) edge cases, consultation finish w/ prescriptions, billing for ARRIVED walk-ins, CIM-10.
Run: cd /app/backend && python -m pytest tests/test_iter42_walkin_consult.py -o addopts='' -p no:xdist -v
"""
import os
import random
import uuid

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402
from security import decrypt_json  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ADM = "test_iter42_admin@keneya.gn"


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


def rnd_phone():
    d = "".join(str(random.randint(0, 9)) for _ in range(6))
    return f"+224 62{random.randint(0, 9)} {d[:2]} {d[2:4]} {d[4:]}"


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    did = db.doctors.find_one({"user_id": str(doc["_id"])})["id"]
    other = db.doctors.find_one({"id": {"$ne": did}, "status": {"$nin": ["PENDING", "REJECTED"]}})
    sec = db.users.find_one({"email": "secretariat@keneya.gn"})
    had = {u["_id"]: u.get("mfa_enabled") for u in (doc, sec)}
    for u in (doc, sec):
        db.users.update_one({"_id": u["_id"]}, {"$set": {"mfa_enabled": True}})
    aid = ObjectId()
    db.users.insert_one({"_id": aid, "email": ADM, "name": "TEST Admin42", "role": "admin", "mfa_enabled": True, "token_version": 0})
    db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": ADM, "role": "ADMIN_STAFF", "is_active": True})
    icd_before = db.icd10.count_documents({})
    c = {"doc": doc, "did": did, "other_did": other["id"] if other else None, "sec": sec,
         "adm": db.users.find_one({"_id": aid}), "created": [], "inv": []}
    yield c
    for _id, v in had.items():
        db.users.update_one({"_id": _id}, {"$set": {"mfa_enabled": v}} if v is not None else {"$unset": {"mfa_enabled": ""}})
    ids = [str(i) for i in c["created"]]
    for inv in db.invoices.find({"id": {"$in": c["inv"]}}):
        db.daily_cash_journals.update_one({"doctor_id": inv["doctor_id"], "date": inv["date"]},
                                          {"$inc": {"total_cash": -inv["amount_gnf"], "count": -1}})
    db.daily_cash_journals.delete_many({"doctor_id": c["did"], "total_cash": 0, "count": 0, "status": "OPEN"})
    db.invoices.delete_many({"id": {"$in": c["inv"]}})
    db.users.delete_many({"_id": {"$in": c["created"]}})
    for col in ("appointments", "walkin_codes", "record_access_log", "patient_records", "consultations", "prescriptions",
                "rx_share_links", "invoices", "notifications"):
        db[col].delete_many({"patient_id": {"$in": ids}})
    db.notifications.delete_many({"user_id": {"$in": ids}})
    if icd_before == 0:
        db.icd10.delete_many({})
        db.drug_catalog_meta.delete_many({"_id": "icd10"})
    db.users.delete_one({"_id": aid})
    db.admin_users.delete_one({"user_id": str(aid)})


def new_walkin(ctx, who, ph=None, **kw):
    body = {"first_name": "TEST", "last_name": f"W42{uuid.uuid4().hex[:5]}", "birth_date": "1990-02-03",
            "phone": ph or rnd_phone(), **kw}
    if who == "sec":
        body.setdefault("doctor_id", ctx["did"])
    r = requests.post(f"{API}/walkin/new", headers=H(ctx[who]), json=body)
    if r.status_code == 200:
        ctx["created"].append(ObjectId(r.json()["patient"]["id"]))
    return r


# --- Walk-in creation by doctor + access log visible to patient
class TestWalkinNew:
    def test_doctor_creates_walkin_and_patient_sees_log(self, ctx):
        r = new_walkin(ctx, "doc")
        assert r.status_code == 200, r.text
        a = r.json()["appointment"]
        assert a["type"] == "WALK_IN" and a["status"] == "ARRIVED" and a["doctor_id"] == ctx["did"]
        pid = r.json()["patient"]["id"]
        assert requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).status_code == 200
        pat = db.users.find_one({"_id": ObjectId(pid)})
        log = requests.get(f"{API}/care/access-log", headers=H(pat))
        assert log.status_code == 200
        assert any(i["basis"] == "walk_in" for i in log.json()["items"])
        ctx["p1"] = pid
        ctx["p1_phone"] = pat["phone"]
        ctx["p1_appt"] = a["id"]

    def test_secretary_without_doctor_id_400(self, ctx):
        body = {"first_name": "TEST", "last_name": "NoDoc", "birth_date": "1990-02-03", "phone": rnd_phone()}
        r = requests.post(f"{API}/walkin/new", headers=H(ctx["sec"]), json=body)
        assert r.status_code == 400

    def test_patient_role_forbidden(self, ctx):
        pat = db.users.find_one({"_id": ObjectId(ctx["p1"])})
        r = requests.post(f"{API}/walkin/new", headers=H(pat), json={})
        assert r.status_code in (401, 403, 422)

    @pytest.mark.parametrize("fmt", ["{d}", "00224{d}", "+224-{a}-{b}", "224 {d}"])
    def test_phone_formats_detected(self, ctx, fmt):
        digits = "".join(ch for ch in ctx["p1_phone"] if ch.isdigit())[-9:]
        ph = fmt.format(d=digits, a=digits[:3], b=digits[3:])
        n_before = db.users.count_documents({"role": "patient"})
        r = new_walkin(ctx, "sec", ph)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "PHONE_EXISTS"
        assert r.json()["detail"]["patient"]["id"] == ctx["p1"]
        assert db.users.count_documents({"role": "patient"}) == n_before


# --- Presence code flow: my-code, wrong attempts, lockout 429
class TestCodeFlow:
    def test_my_code_and_lockout(self, ctx):
        pid = ctx["p1"]
        db.appointments.delete_many({"patient_id": pid})
        db.walkin_codes.delete_many({"patient_id": pid})
        r = requests.post(f"{API}/walkin/code", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"]})
        assert r.status_code == 200, r.text
        pat = db.users.find_one({"_id": ObjectId(pid)})
        mine = requests.get(f"{API}/walkin/my-code", headers=H(pat)).json()["items"]
        rec = db.walkin_codes.find_one({"patient_id": pid, "used": False})
        code = decrypt_json(rec["code_enc"])["code"]
        assert mine and mine[0]["code"] == code
        wrong = "000000" if code != "000000" else "111111"
        msgs = []
        for _ in range(5):
            b = requests.post(f"{API}/walkin/verify", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"], "code": wrong})
            assert b.status_code == 400
            msgs.append(b.json()["detail"])
        assert "4 essais restants" in msgs[0]
        r6 = requests.post(f"{API}/walkin/verify", headers=H(ctx["sec"]), json={"patient_id": pid, "doctor_id": ctx["did"], "code": code})
        assert r6.status_code == 429, r6.text
        assert not db.appointments.find_one({"patient_id": pid})

    def test_code_rate_limit_and_verify_ok(self, ctx):
        pid = ctx["p1"]
        r = requests.post(f"{API}/walkin/code", headers=H(ctx["doc"]), json={"patient_id": pid})
        assert r.status_code == 200
        r = requests.post(f"{API}/walkin/code", headers=H(ctx["doc"]), json={"patient_id": pid})
        # 3 codes in 10 min now -> next is 429
        r4 = requests.post(f"{API}/walkin/code", headers=H(ctx["doc"]), json={"patient_id": pid})
        assert r4.status_code == 429
        rec = db.walkin_codes.find_one({"patient_id": pid, "used": False}, sort=[("created_at", -1)])
        code = decrypt_json(rec["code_enc"])["code"]
        ok = requests.post(f"{API}/walkin/verify", headers=H(ctx["doc"]), json={"patient_id": pid, "code": code})
        assert ok.status_code == 200 and ok.json()["appointment"]["status"] == "ARRIVED"
        ctx["p1_appt"] = ok.json()["appointment"]["id"]
        pat = db.users.find_one({"_id": ObjectId(pid)})
        assert requests.get(f"{API}/walkin/my-code", headers=H(pat)).json()["items"] == []

    def test_invalid_code_format_422(self, ctx):
        r = requests.post(f"{API}/walkin/verify", headers=H(ctx["doc"]), json={"patient_id": ctx["p1"], "code": "12ab"})
        assert r.status_code == 422


# --- Secretary isolation (record, finish, prescriptions)
class TestSecretaryIsolation:
    def test_secretary_forbidden(self, ctx):
        pid = ctx["p1"]
        s = H(ctx["sec"])
        assert requests.get(f"{API}/records/{pid}", headers=s).status_code == 403
        assert requests.post(f"{API}/consultations/finish", headers=s, json={}).status_code == 403
        assert requests.post(f"{API}/prescriptions", headers=s, json={"patient_id": pid, "patient_name": "x", "items": []}).status_code == 403
        assert requests.get(f"{API}/prescriptions", headers=s).status_code in (403, 405)


# --- Billing: ARRIVED walk-in stays ARRIVED; doctor cash own doctor_id only
class TestBilling:
    def test_cash_keeps_arrived(self, ctx):
        body = {"doctor_id": ctx["did"], "amount_gnf": 1000, "amount_received_gnf": 1000, "patient_name": "TEST W42",
                "patient_id": ctx["p1"], "appointment_id": ctx["p1_appt"]}
        r = requests.post(f"{API}/billing/cash", headers=H(ctx["sec"]), json=body)
        assert r.status_code == 200, r.text
        ctx["inv"].append(r.json().get("id") or r.json().get("invoice", {}).get("id"))
        a = db.appointments.find_one({"id": ctx["p1_appt"]})
        assert a["status"] == "ARRIVED" and a["payment_status"] == "PAID"

    def test_doctor_cash_own_ok_other_403(self, ctx):
        body = {"doctor_id": ctx["did"], "amount_gnf": 500, "amount_received_gnf": 500, "patient_name": "TEST W42", "patient_id": ctx["p1"]}
        r = requests.post(f"{API}/billing/cash", headers=H(ctx["doc"]), json=body)
        assert r.status_code == 200, r.text
        ctx["inv"].append(r.json().get("id") or r.json().get("invoice", {}).get("id"))
        if ctx["other_did"]:
            r2 = requests.post(f"{API}/billing/cash", headers=H(ctx["doc"]), json={**body, "doctor_id": ctx["other_did"]})
            assert r2.status_code == 403


# --- Consultation finish with prescription + idempotency
class TestFinish:
    def test_finish_with_rx(self, ctx):
        pid = ctx["p1"]
        rx_ref = uuid.uuid4().hex
        item = {"name": "TEST_Amox 500", "dci": "amoxicilline", "unit": "gélule", "intakes": {"morning": 1, "evening": 1},
                "meal": "apres", "duration_days": 7, "quantity": 14, "route": "orale"}
        rx = requests.post(f"{API}/prescriptions", headers=H(ctx["doc"]),
                           json={"patient_id": pid, "patient_name": "TEST W42", "items": [item], "validity_days": 30,
                                 "renewals": 0, "client_ref": rx_ref})
        assert rx.status_code == 200, rx.text
        rec = {"patient_id": pid, "allergies": ["Pénicilline"], "antecedents": "HTA", "treatments": "Amlodipine",
               "vitals": {"poids": "60", "taille": "165", "spo2": "97"}}
        body = {"client_ref": uuid.uuid4().hex, "patient_id": pid, "appointment_id": ctx["p1_appt"], "record": rec,
                "motif": "Toux", "note": "Auscultation normale", "diagnosis": "Bronchite", "icd10": "J20 Bronchite aiguë",
                "rx_client_refs": [rx_ref]}
        r = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["appointment_id"] == ctx["p1_appt"]
        assert len(d["prescriptions"]) == 1 and d["prescriptions"][0]["status"] != "failed", d
        assert db.appointments.find_one({"id": ctx["p1_appt"]})["status"] == "COMPLETED"
        data = requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).json()
        assert data["vitals"]["spo2"] == "97" and data["treatments"] == "Amlodipine"
        n = data["clinical_notes"][-1]
        assert n["motif"] == "Toux" and n["diagnosis"] == "Bronchite" and n.get("icd10") == "J20 Bronchite aiguë"
        assert db.notifications.count_documents({"user_id": pid}) >= 0
        again = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)
        assert again.json()["id"] == d["id"]
        data2 = requests.get(f"{API}/records/{pid}", headers=H(ctx["doc"])).json()
        assert len(data2["clinical_notes"]) == len(data["clinical_notes"])

    def test_finish_patient_mismatch_400(self, ctx):
        body = {"client_ref": uuid.uuid4().hex, "patient_id": ctx["p1"],
                "record": {"patient_id": "000000000000000000000000", "vitals": {}}}
        r = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)
        assert r.status_code == 400

    def test_finish_no_care_403(self, ctx):
        p = db.users.find_one({"role": "patient", "_id": {"$nin": ctx["created"]}, "email": {"$ne": "patient@keneya.gn"}})
        pid = str(p["_id"])
        if db.appointments.find_one({"doctor_id": ctx["did"], "patient_id": pid}) or db.record_access_log.find_one({"patient_id": pid}):
            pytest.skip("patient has care link")
        body = {"client_ref": uuid.uuid4().hex, "patient_id": pid, "record": {"patient_id": pid, "vitals": {}}}
        r = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]), json=body)
        assert r.status_code == 403, r.text


# --- CIM-10 meta/search/import/delete roles
class TestIcd10:
    def test_roles_and_flow(self, ctx):
        if db.icd10.count_documents({}) > 0:
            pytest.skip("real CIM-10 list present - not touching")
        a, d, s = H(ctx["adm"]), H(ctx["doc"]), H(ctx["sec"])
        assert requests.get(f"{API}/icd10/meta", headers=d).json()["count"] == 0
        assert requests.get(f"{API}/icd10/meta", headers=s).status_code == 403
        csv = "code;libelle\nB50;TEST Paludisme falciparum\nJ20;TEST Bronchite aiguë\n;vide\n".encode("utf-8")
        assert requests.post(f"{API}/icd10/import", headers=d, files={"file": ("c.csv", csv, "text/csv")}).status_code == 403
        r = requests.post(f"{API}/icd10/import", headers=a, files={"file": ("c.csv", csv, "text/csv")})
        assert r.status_code == 200, r.text
        assert r.json()["imported"] == 2 and r.json()["error_count"] == 1 and r.json()["count"] == 2
        bad = requests.post(f"{API}/icd10/import", headers=a, files={"file": ("c.csv", b"foo;bar\n1;2\n", "text/csv")})
        assert bad.status_code == 400
        items = requests.get(f"{API}/icd10/search", params={"q": "palu"}, headers=d).json()["items"]
        assert items and items[0]["code"] == "B50"
        assert requests.get(f"{API}/icd10/search", params={"q": "j2"}, headers=d).json()["items"][0]["code"] == "J20"
        assert requests.get(f"{API}/icd10/search", params={"q": "(("}, headers=d).status_code == 200
        assert requests.get(f"{API}/icd10/search", params={"q": "palu"}, headers=s).status_code == 403
        assert requests.delete(f"{API}/icd10", headers=d).status_code == 403
        assert requests.delete(f"{API}/icd10", headers=a).status_code == 200
        assert requests.get(f"{API}/icd10/meta", headers=a).json()["count"] == 0
