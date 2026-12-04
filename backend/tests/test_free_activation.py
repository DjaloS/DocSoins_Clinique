# Free plan activation (admin setting free_activation_enabled + POST /api/v1/subscriptions/activate-free)
# Run phase "pre" (before UI) then phase "post" (after UI activated CLINIQUE): PHASE=pre|post pytest ...
import os
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PHASE = os.environ.get("PHASE", "pre")
DOC_ID = "6b0b950e2d8ca52bfb5d3158"
TOK = open("/tmp/tok_forfait.txt").read().strip()


def _env(k):
    for line in open("/app/backend/.env"):
        if line.startswith(k + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": "admin.demo@keneya.gn", "password": _env("SEED_USER_PASSWORD")})
    if r.status_code != 200:
        pytest.skip(f"admin login failed {r.status_code} {r.text[:200]}")
    return s


@pytest.fixture(scope="module")
def doc():
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {TOK}"
    return s


def plans_flag():
    return requests.get(f"{BASE_URL}/api/v1/subscriptions/plans").json()["free_activation"]


@pytest.mark.skipif(PHASE != "pre", reason="pre phase")
class TestPre:
    def test_default_false_and_403(self, doc):
        assert plans_flag() is False
        r = doc.post(f"{BASE_URL}/api/v1/subscriptions/activate-free", json={"plan_name": "CABINET"})
        assert r.status_code == 403, r.text
        assert "sans paiement" in r.json()["detail"]

    def test_admin_enable(self, admin):
        r = admin.patch(f"{BASE_URL}/api/admin/settings", json={"free_activation_enabled": True})
        assert r.status_code == 200, r.text
        assert plans_flag() is True
        g = admin.get(f"{BASE_URL}/api/admin/settings").json()
        assert g.get("free_activation_enabled") is True

    def test_non_doctor_forbidden(self, admin):
        r = admin.post(f"{BASE_URL}/api/v1/subscriptions/activate-free", json={"plan_name": "CABINET"})
        assert r.status_code in (401, 403)

    def test_invalid_months_and_plan(self, doc):
        assert doc.post(f"{BASE_URL}/api/v1/subscriptions/activate-free", json={"plan_name": "CABINET", "months": 2}).status_code == 400
        assert doc.post(f"{BASE_URL}/api/v1/subscriptions/activate-free", json={"plan_name": "FOO"}).status_code == 422

    def test_clinique_missing_fields_400(self, doc):
        for body in ({"plan_name": "CLINIQUE"}, {"plan_name": "CLINIQUE", "clinic_name": "TEST X"},
                     {"plan_name": "CLINIQUE", "clinic_city": "Conakry"}, {"plan_name": "CLINIQUE", "clinic_name": " ", "clinic_city": "C"}):
            r = doc.post(f"{BASE_URL}/api/v1/subscriptions/activate-free", json=body)
            assert r.status_code == 400, (body, r.text)
        assert mdb.clinic_tenants.count_documents({"owner_user_id": DOC_ID}) == 0

    def test_cabinet_activates_without_clinic(self, doc):
        r = doc.post(f"{BASE_URL}/api/v1/subscriptions/activate-free", json={"plan_name": "CABINET"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["subscription"]["plan_name"] == "CABINET" and d["subscription"]["active"] is True
        assert d["clinic_id"] is None and d["clinic_mode"] is False
        me = doc.get(f"{BASE_URL}/api/v1/subscriptions/me").json()["subscription"]
        assert me["plan_name"] == "CABINET" and me["status"] == "ACTIVE"
        assert mdb.clinic_tenants.count_documents({"owner_user_id": DOC_ID}) == 0
        assert mdb.subscription_payments.count_documents({"user_id": DOC_ID, "provider": "FREE", "plan_name": "CABINET", "amount_gnf": 0}) == 1


@pytest.mark.skipif(PHASE != "post", reason="post phase")
class TestPost:
    def test_db_subscription_clinique(self):
        s = mdb.subscriptions.find_one({"user_id": DOC_ID})
        assert s["plan_name"] == "CLINIQUE" and s["status"] == "ACTIVE"
        c = list(mdb.clinic_tenants.find({"owner_user_id": DOC_ID}))
        assert len(c) == 1 and c[0]["name"] == "TEST Clinique Forfait" and c[0]["city"] == "Conakry" and c[0]["address"] == "Rue TEST"
        m = mdb.clinic_members.find_one({"clinic_id": c[0]["id"], "user_id": DOC_ID})
        assert set(m["roles"]) == {"directeur", "administratrice", "medecin"}

    def test_clinic_me(self, doc):
        r = doc.get(f"{BASE_URL}/api/clinic/me")
        assert r.status_code == 200, r.text
        d = r.json()
        print(str(d)[:800])
        assert d.get("clinic_access") is True
        assert "TEST Clinique Forfait" in str(d)

    def test_reactivate_no_second_clinic(self, doc):
        r = doc.post(f"{BASE_URL}/api/v1/subscriptions/activate-free",
                     json={"plan_name": "CLINIQUE", "clinic_name": "TEST Clinique Autre", "clinic_city": "Kindia"})
        assert r.status_code == 200, r.text
        cid = mdb.clinic_tenants.find_one({"owner_user_id": DOC_ID})["id"]
        assert r.json()["clinic_id"] == cid
        assert mdb.clinic_tenants.count_documents({"owner_user_id": DOC_ID}) == 1
        assert mdb.clinic_members.count_documents({"clinic_id": cid}) == 1
