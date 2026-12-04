"""Iter40 — retest of fixes: Rx correction same-patient + atomic cancel; drug import replace keeps ids,
0-row replace rejected, invalid mode rejected, bulk counts.
Run: cd /app/backend && python -m pytest tests/test_iter40_rx_fixes.py -n0 -v
"""
import os
import threading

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
TEST_ADMIN_EMAIL = "test_iter40_admin@keneya.gn"


def _tok(u):
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    pat = db.users.find_one({"email": "patient@keneya.gn"})
    other = db.users.find_one({"role": "patient", "_id": {"$ne": pat["_id"]}})
    doc_mfa = doc.get("mfa_enabled")
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"mfa_enabled": True}})
    aid = ObjectId()
    db.users.insert_one({"_id": aid, "email": TEST_ADMIN_EMAIL, "name": "TEST Admin", "role": "admin",
                         "mfa_enabled": True, "token_version": 0})
    db.admin_users.insert_one({"user_id": str(aid), "id": str(aid), "email": TEST_ADMIN_EMAIL, "role": "ADMIN_STAFF",
                               "is_active": True})
    rx_before = {d["id"] for d in db.prescriptions.find({}, {"id": 1})}
    meta_backup = db.drug_catalog_meta.find_one({"_id": "catalog"})
    yield {"doc": _tok(doc), "admin": _tok(db.users.find_one({"_id": aid})), "pid": str(pat["_id"]),
           "pname": pat["name"], "other_pid": str(other["_id"]), "other_name": other["name"]}
    new_rx = [d["id"] for d in db.prescriptions.find({}, {"id": 1}) if d["id"] not in rx_before]
    db.prescriptions.delete_many({"id": {"$in": new_rx}})
    db.rx_share_links.delete_many({"prescription_id": {"$in": new_rx}})
    db.drug_catalog.delete_many({})
    if meta_backup:
        db.drug_catalog_meta.replace_one({"_id": "catalog"}, meta_backup)
    else:
        db.drug_catalog_meta.delete_many({"_id": "catalog"})
    db.users.delete_one({"_id": aid})
    db.admin_users.delete_one({"user_id": str(aid)})
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"mfa_enabled": doc_mfa}} if doc_mfa is not None else {"$unset": {"mfa_enabled": ""}})


ITEM = {"name": "TEST_Amox 500", "dci": "amoxicilline", "unit": "gélule", "intakes": {"morning": 1, "evening": 1},
        "meal": "apres", "duration_days": 7, "quantity": 14, "route": "orale"}


def _rx(ctx, pid=None, pname=None, **kw):
    body = {"patient_id": pid or ctx["pid"], "patient_name": pname or ctx["pname"], "items": [ITEM],
            "validity_days": 30, "renewals": 0, **kw}
    return requests.post(API + "/prescriptions", headers=ctx["doc"], json=body)


# --- Prescription correction fixes
class TestRxCorrection:
    def test_replace_other_patient_400(self, ctx):
        p = _rx(ctx).json()
        r = _rx(ctx, pid=ctx["other_pid"], pname=ctx["other_name"], replaces_id=p["id"])
        assert r.status_code in (400, 403), r.text  # 403 si aucun lien de soin avec l'autre patient
        assert db.prescriptions.find_one({"id": p["id"]})["status"] == "ISSUED"

    def test_second_correction_409(self, ctx):
        p = _rx(ctx).json()
        r1 = _rx(ctx, replaces_id=p["id"])
        assert r1.status_code == 200 and r1.json()["version"] == 2
        r2 = _rx(ctx, replaces_id=p["id"])
        assert r2.status_code == 409
        assert db.prescriptions.count_documents({"replaces_id": p["id"]}) == 1

    def test_concurrent_corrections_only_one_wins(self, ctx):
        p = _rx(ctx).json()
        codes = []

        def go():
            codes.append(_rx(ctx, replaces_id=p["id"]).status_code)
        ts = [threading.Thread(target=go) for _ in range(5)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        assert codes.count(200) == 1, codes
        assert all(c in (200, 409) for c in codes), codes
        assert db.prescriptions.count_documents({"replaces_id": p["id"]}) == 1
        old = db.prescriptions.find_one({"id": p["id"]})
        assert old["status"] == "CANCELLED" and old.get("superseded_by")


def _imp(ctx, csv, mode):
    return requests.post(API + "/drugs/import", headers=ctx["admin"], files={"file": ("TEST.csv", csv.encode())},
                         data={"mode": mode})


H = "dci;nom_commercial;forme;dosage;voie;dose_ref_mg_kg_jour;source\n"


# --- Drug import fixes
class TestImport:
    def test_invalid_mode_400(self, ctx):
        r = _imp(ctx, H + "TEST_a;;gélule;1 mg;orale;;T\n", "bogus")
        assert r.status_code == 400

    def test_replace_keeps_ids_and_deletes_missing(self, ctx):
        db.drug_catalog.delete_many({})
        r = _imp(ctx, H + "TEST_amox;;gélule;500 mg;orale;;T\nTEST_para;;comprimé;500 mg;orale;;T\nTEST_ibu;;comprimé;400 mg;orale;;T\n", "append")
        assert r.status_code == 200 and r.json()["added"] == 3 and r.json()["updated"] == 0 and r.json()["count"] == 3
        before = {d["dci"]: d["id"] for d in db.drug_catalog.find({})}
        # replace: amox unchanged key (route/source changed), para dropped, ibu kept, new metro
        r = _imp(ctx, H + "TEST_amox;;gélule;500 mg;orale;50;NEW\nTEST_ibu;;comprimé;400 mg;orale;;T\nTEST_metro;;comprimé;250 mg;orale;;T\n", "replace")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["added"] == 1 and j["updated"] == 2 and j["count"] == 3, j
        after = {d["dci"]: d for d in db.drug_catalog.find({})}
        assert set(after) == {"TEST_amox", "TEST_ibu", "TEST_metro"}
        assert after["TEST_amox"]["id"] == before["TEST_amox"] and after["TEST_ibu"]["id"] == before["TEST_ibu"]
        assert after["TEST_amox"]["ref_mg_kg_day"] == 50 and after["TEST_amox"]["source"] == "NEW"

    def test_replace_zero_valid_rows_400_unchanged(self, ctx):
        before = sorted(d["id"] for d in db.drug_catalog.find({}))
        r = _imp(ctx, H + ";X;comprimé;1 mg;orale;;T\n", "replace")
        assert r.status_code == 400
        assert sorted(d["id"] for d in db.drug_catalog.find({})) == before and len(before) == 3

    def test_append_dup_rows_counts(self, ctx):
        r = _imp(ctx, H + "TEST_amox;;gélule;500 mg;orale;;T\nTEST_new;;sachet;1 g;orale;;T\n", "append")
        j = r.json()
        assert r.status_code == 200 and j["added"] == 1 and j["updated"] == 1 and j["count"] == 4, j

    def test_catalog_endpoint_hides_key(self, ctx):
        items = requests.get(API + "/drugs/catalog", headers=ctx["doc"]).json()["items"]
        assert items and all("key" not in i and "_id" not in i and i.get("id") for i in items)
