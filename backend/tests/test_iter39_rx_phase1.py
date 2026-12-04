"""Iter39 — Prescription Phase 1: drug catalog CSV import, favorites, templates, structured Rx,
versions/statuses, share links, DMP new fields. Mints JWTs; creates a TEST_ admin; cleans everything.
Run: cd /app/backend && python -m pytest tests/test_iter39_rx_phase1.py -v
"""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

BASE = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/")
API = BASE + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TEST_ADMIN_EMAIL = "test_iter39_admin@keneya.gn"


def _tok(u):
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    sec = db.users.find_one({"email": "secretariat@keneya.gn"})
    pat = db.users.find_one({"email": "patient@keneya.gn"})
    doc_mfa, sec_mfa = doc.get("mfa_enabled"), sec.get("mfa_enabled")
    db.users.update_many({"_id": {"$in": [doc["_id"], sec["_id"]]}}, {"$set": {"mfa_enabled": True}})
    aid = ObjectId()
    db.users.insert_one({"_id": aid, "email": TEST_ADMIN_EMAIL, "name": "TEST Admin", "role": "admin",
                         "mfa_enabled": True, "token_version": 0})
    db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": TEST_ADMIN_EMAIL, "role": "ADMIN_STAFF",
                               "is_active": True})
    rec_backup = db.patient_records.find_one({"patient_id": str(pat["_id"])})
    rx_before = {d["id"] for d in db.prescriptions.find({}, {"id": 1})}
    meta_backup = db.drug_catalog_meta.find_one({"_id": "catalog"})
    admin = db.users.find_one({"_id": aid})
    yield {"doc": _tok(doc), "sec": _tok(sec), "pat": _tok(pat), "admin": _tok(admin), "pid": str(pat["_id"]),
           "pname": pat["name"], "doc_id": str(doc["_id"])}
    # teardown
    new_rx = [d["id"] for d in db.prescriptions.find({}, {"id": 1}) if d["id"] not in rx_before]
    db.prescriptions.delete_many({"id": {"$in": new_rx}})
    db.rx_share_links.delete_many({"prescription_id": {"$in": new_rx}})
    db.rx_share_links.delete_many({"created_by": "TEST"})
    db.rx_templates.delete_many({"name": {"$regex": "^TEST_"}})
    db.rx_favorites.delete_many({"doctor_id": str(doc["_id"])})
    db.drug_catalog.delete_many({})
    if meta_backup:
        db.drug_catalog_meta.replace_one({"_id": "catalog"}, meta_backup)
    if rec_backup:
        db.patient_records.replace_one({"_id": rec_backup["_id"]}, rec_backup)
    else:
        db.patient_records.delete_many({"patient_id": str(pat["_id"])})
    db.users.delete_one({"_id": aid})
    db.admin_users.delete_one({"user_id": str(aid)})
    for u, v in ((doc, doc_mfa), (sec, sec_mfa)):
        db.users.update_one({"_id": u["_id"]}, {"$set": {"mfa_enabled": v}} if v is not None else {"$unset": {"mfa_enabled": ""}})


CSV = ("dci;nom_commercial;forme;dosage;voie;dose_ref_mg_kg_jour;source\n"
       "TEST_amoxicilline;;gélule;500 mg;orale;50;TEST\n"
       "TEST_amoxicilline;TEST_Clamoxyl;gélule;500 mg;orale;50;TEST\n"
       ";SansDci;comprimé;1 mg;orale;;TEST\n"
       "TEST_paracetamol;;comprimé;500 mg;orale;abc;TEST\n"
       "TEST_amoxicilline;;gélule;500 mg;orale;50;TEST\n")


# --- Drug catalog
class TestCatalog:
    def test_template_public(self):
        r = requests.get(API + "/drugs/template.csv")
        assert r.status_code == 200
        t = r.content.decode("utf-8-sig")
        assert t.splitlines()[0] == "dci;nom_commercial;forme;dosage;voie;dose_ref_mg_kg_jour;source"
        assert len(t.strip().splitlines()) == 3

    def test_old_drugs_endpoint_removed(self, ctx):
        r = requests.get(API + "/prescriptions/drugs", headers=ctx["doc"])
        assert r.status_code in (404, 405)

    def test_import_forbidden_for_doctor_and_secretary(self, ctx):
        for k in ("doc", "sec"):
            r = requests.post(API + "/drugs/import", headers=ctx[k], files={"file": ("a.csv", CSV.encode())}, data={"mode": "append"})
            assert r.status_code == 403, k

    def test_import_missing_dci_column(self, ctx):
        r = requests.post(API + "/drugs/import", headers=ctx["admin"], files={"file": ("a.csv", b"nom;forme\nx;y\n")})
        assert r.status_code == 400

    def test_import_admin_with_errors_and_dedup(self, ctx):
        r = requests.post(API + "/drugs/import", headers=ctx["admin"], files={"file": ("TEST.csv", CSV.encode())},
                          data={"mode": "replace"})
        assert r.status_code == 200, r.text
        d = r.json()
        print(d)
        assert d["added"] == 2 and d["updated"] == 1
        assert d["error_count"] == 2
        assert {e["line"] for e in d["errors"]} == {4, 5}
        assert d["count"] == 2

    def test_catalog_doctor_access_and_secretary_denied(self, ctx):
        r = requests.get(API + "/drugs/catalog", headers=ctx["doc"])
        assert r.status_code == 200
        d = r.json()
        assert d["count"] == 2 and len(d["items"]) == 2
        assert d["interactions_configured"] is False
        it = d["items"][0]
        assert "_id" not in it and "key" not in it and it["ref_mg_kg_day"] == 50
        assert requests.get(API + "/drugs/catalog/meta", headers=ctx["doc"]).json()["count"] == 2
        assert requests.get(API + "/drugs/catalog", headers=ctx["sec"]).status_code == 403
        assert requests.get(API + "/drugs/catalog", headers=ctx["pat"]).status_code == 403

    def test_append_comma_delimiter(self, ctx):
        r = requests.post(API + "/drugs/import", headers=ctx["admin"],
                          files={"file": ("b.csv", "dci,forme\nTEST_ibuprofene,comprimé\n".encode())}, data={"mode": "append"})
        assert r.status_code == 200 and r.json()["count"] == 3

    def test_delete_catalog_admin_only(self, ctx):
        assert requests.delete(API + "/drugs/catalog", headers=ctx["doc"]).status_code == 403
        # keep catalog for later tests; delete tested in teardown-like final test
        r = requests.delete(API + "/drugs/catalog", headers=ctx["admin"])
        assert r.status_code == 200 and r.json()["deleted"] == 3
        assert requests.get(API + "/drugs/catalog/meta", headers=ctx["admin"]).json()["count"] == 0


# --- Favorites / templates
class TestFavTemplates:
    def test_favorites(self, ctx):
        r = requests.put(API + "/drugs/favorites", headers=ctx["doc"], json={"keys": ["a", "a", " b ", ""]})
        assert r.status_code == 200 and r.json()["keys"] == ["a", "b"]
        assert requests.get(API + "/drugs/favorites", headers=ctx["doc"]).json()["keys"] == ["a", "b"]
        assert requests.get(API + "/drugs/favorites", headers=ctx["sec"]).status_code == 403

    def test_templates_crud(self, ctx):
        r = requests.post(API + "/drugs/templates", headers=ctx["doc"],
                          json={"name": "TEST_tpl", "items": [{"name": "X", "intakes": {"morning": 1}}]})
        assert r.status_code == 200
        tid = r.json()["id"]
        lst = requests.get(API + "/drugs/templates", headers=ctx["doc"]).json()["items"]
        assert any(t["id"] == tid and t["name"] == "TEST_tpl" for t in lst)
        assert requests.delete(API + f"/drugs/templates/{tid}", headers=ctx["admin"]).status_code == 403
        assert requests.delete(API + f"/drugs/templates/{tid}", headers=ctx["doc"]).status_code == 200
        assert requests.delete(API + f"/drugs/templates/{tid}", headers=ctx["doc"]).status_code == 404

    def test_template_validation(self, ctx):
        r = requests.post(API + "/drugs/templates", headers=ctx["doc"], json={"name": "TEST_empty", "items": []})
        assert r.status_code == 422


ITEM = {"name": "TEST_Amox 500", "dci": "amoxicilline", "unit": "gélule", "intakes": {"morning": 1, "evening": 1},
        "meal": "apres", "duration_days": 5, "quantity": 10, "non_substitutable": True, "route": "orale"}


# --- Prescriptions lifecycle
class TestPrescriptions:
    def _create(self, ctx, **kw):
        body = {"patient_id": ctx["pid"], "patient_name": ctx["pname"], "items": [ITEM], "validity_days": 30,
                "renewals": 2, "patient_weight": "70", "alerts_ack": ["allergy:x"], **kw}
        return requests.post(API + "/prescriptions", headers=ctx["doc"], json=body)

    def test_create_and_lifecycle(self, ctx):
        r = self._create(ctx)
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["status"] == "ISSUED" and p["version"] == 1 and p["renewals"] == 2
        assert p["patient_weight"] == "70" and p["alerts_ack"] == ["allergy:x"]
        assert p["items"][0]["intakes"]["morning"] == 1 and p["items"][0]["non_substitutable"] is True
        vu = datetime.fromisoformat(p["valid_until"])
        assert abs((vu - datetime.now(timezone.utc)).days - 30) <= 1
        hist = requests.get(API + f"/prescriptions/patient/{ctx['pid']}", headers=ctx["doc"]).json()["items"]
        assert any(h["id"] == p["id"] and h["mine"] for h in hist)
        # revise -> v2
        r2 = self._create(ctx, replaces_id=p["id"])
        assert r2.status_code == 200
        p2 = r2.json()
        assert p2["version"] == 2 and p2["replaces_id"] == p["id"]
        old = requests.get(API + f"/prescriptions/verify/{p['code']}").json()
        assert old["status"] == "CANCELLED" and old["valid"] is False
        # revising cancelled -> 409
        assert self._create(ctx, replaces_id=p["id"]).status_code == 409
        # verify v2
        v = requests.get(API + f"/prescriptions/verify/{p2['code']}").json()
        assert v["status"] == "ISSUED" and v["valid"] is True and v["expired"] is False and v["version"] == 2
        # dispense: doctor forbidden, admin ok
        assert requests.post(API + f"/prescriptions/{p2['id']}/dispense", headers=ctx["doc"], json={"status": "PARTIAL"}).status_code == 403
        assert requests.post(API + f"/prescriptions/{p2['id']}/dispense", headers=ctx["admin"], json={"status": "BAD"}).status_code == 422
        r = requests.post(API + f"/prescriptions/{p2['id']}/dispense", headers=ctx["admin"], json={"status": "PARTIAL"})
        assert r.status_code == 200 and r.json()["status"] == "PARTIAL"
        assert requests.get(API + f"/prescriptions/verify/{p2['code']}").json()["valid"] is True
        r = requests.post(API + f"/prescriptions/{p2['id']}/dispense", headers=ctx["admin"], json={"status": "DISPENSED"})
        assert r.status_code == 200
        v = requests.get(API + f"/prescriptions/verify/{p2['code']}").json()
        assert v["status"] == "DISPENSED" and v["valid"] is False
        # cancel dispensed -> 409; revise dispensed -> 409
        assert requests.post(API + f"/prescriptions/{p2['id']}/cancel", headers=ctx["doc"]).status_code == 409
        assert self._create(ctx, replaces_id=p2["id"]).status_code == 409

    def test_cancel(self, ctx):
        p = self._create(ctx).json()
        assert requests.post(API + f"/prescriptions/{p['id']}/cancel", headers=ctx["sec"]).status_code == 403
        r = requests.post(API + f"/prescriptions/{p['id']}/cancel", headers=ctx["doc"])
        assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
        assert requests.post(API + f"/prescriptions/{p['id']}/cancel", headers=ctx["doc"]).status_code == 409
        # share cancelled -> 409
        assert requests.post(API + f"/prescriptions/{p['id']}/share", headers=ctx["doc"], json={"channel": "SMS"}).status_code == 409

    def test_expired_verify(self, ctx):
        p = self._create(ctx).json()
        db.prescriptions.update_one({"id": p["id"]}, {"$set": {"valid_until": "2020-01-01T00:00:00+00:00"}})
        v = requests.get(API + f"/prescriptions/verify/{p['code']}").json()
        assert v["expired"] is True and v["valid"] is False

    def test_validation(self, ctx):
        assert self._create(ctx, validity_days=0).status_code == 422
        assert self._create(ctx, renewals=13).status_code == 422
        assert self._create(ctx, items=[]).status_code == 422
        assert self._create(ctx, patient_id="bad").status_code in (400, 403)  # lien de soin vérifié en premier

    def test_share_and_public_link(self, ctx):
        p = self._create(ctx).json()
        for ch in ("SMS", "WHATSAPP"):
            r = requests.post(API + f"/prescriptions/{p['id']}/share", headers=ctx["doc"], json={"channel": ch})
            assert r.status_code == 200, r.text
            d = r.json()
            print(d)
            assert d["status"] in ("simulated", "sent", "failed") and d["channel"] == ch
            assert "token" not in d and "link" not in d
        assert requests.post(API + f"/prescriptions/{p['id']}/share", headers=ctx["doc"], json={"channel": "EMAIL"}).status_code == 422
        links = list(db.rx_share_links.find({"prescription_id": p["id"]}))
        assert len(links) == 2 and all(len(l["token_hash"]) == 64 for l in links)
        good, bad = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        now = datetime.now(timezone.utc)
        db.rx_share_links.insert_many([
            {"token_hash": hashlib.sha256(good.encode()).hexdigest(), "prescription_id": p["id"],
             "expires_at": (now + timedelta(hours=1)).isoformat(), "created_by": "TEST"},
            {"token_hash": hashlib.sha256(bad.encode()).hexdigest(), "prescription_id": p["id"],
             "expires_at": (now - timedelta(hours=1)).isoformat(), "created_by": "TEST"}])
        r = requests.get(API + f"/prescriptions/shared/{good}")
        assert r.status_code == 200
        d = r.json()
        assert d["code"] == p["code"] and "patient_id" not in d and "alerts_ack" not in d
        assert d["items"][0]["name"] == ITEM["name"] and "doctor" in d
        assert requests.get(API + f"/prescriptions/shared/{bad}").status_code == 404
        assert requests.get(API + "/prescriptions/shared/nonexistent").status_code == 404


# --- DMP new fields
class TestRecords:
    def test_record_new_fields(self, ctx):
        body = {"patient_id": ctx["pid"], "allergies": ["TEST_Pénicilline"], "antecedents": "", "vitals": {"taille": "165", "poids": "60"},
                "pregnant": True, "due_date": "2026-06-01", "breastfeeding": True}
        r = requests.put(API + "/records", headers=ctx["doc"], json=body)
        assert r.status_code == 200, r.text
        g = requests.get(API + f"/records/{ctx['pid']}", headers=ctx["doc"]).json()
        assert g["pregnant"] is True and g["due_date"] == "2026-06-01" and g["breastfeeding"] is True
        assert g["vitals"]["taille"] == "165" and g["patient_birth_date"] == "1990-05-14"
        # pregnant false clears due_date
        body.update(pregnant=False)
        requests.put(API + "/records", headers=ctx["doc"], json=body)
        g = requests.get(API + f"/records/{ctx['pid']}", headers=ctx["doc"]).json()
        assert g["pregnant"] is False and g["due_date"] is None


# --- Secretary isolation
BLOCKED = [("GET", "/records/{pid}", None), ("PUT", "/records", {"patient_id": "{pid}"}),
           ("POST", "/records/note", {"patient_id": "{pid}", "note": "test"}),
           ("GET", "/prescriptions/patient/{pid}", None),
           ("POST", "/prescriptions", {"patient_id": "{pid}", "patient_name": "x", "items": [{"name": "x"}]})]


@pytest.mark.parametrize("method,path,body", BLOCKED)
def test_secretary_blocked(ctx, method, path, body):
    pid = ctx["pid"]
    js = {k: (v.replace("{pid}", pid) if isinstance(v, str) else v) for k, v in body.items()} if body else None
    r = requests.request(method, API + path.replace("{pid}", pid), headers=ctx["sec"], json=js)
    assert r.status_code == 403, r.text


def test_secretary_keeps_agenda_and_cash(ctx):
    for path in ("/appointments/doctor", "/billing/journals"):
        assert requests.get(API + path, headers=ctx["sec"]).status_code == 200, path
