# Lot 1 navigation: /api/documents, /api/documents/nav, global search /api/patients/mine
import os
import pytest
import requests
from dotenv import dotenv_values

FE = dotenv_values("/app/frontend/.env")
BE = dotenv_values("/app/backend/.env")
BASE_URL = FE["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = BE["SEED_USER_PASSWORD"]


def _login(email):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PWD})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    return s


@pytest.fixture(scope="module")
def doc():
    return _login("dr.diallo@keneya.gn")


@pytest.fixture(scope="module")
def sec():
    return _login("secretariat@keneya.gn")


# Documents list - doctor
def test_documents_doctor(doc):
    r = doc.get(f"{BASE_URL}/api/documents")
    assert r.status_code == 200
    d = r.json()
    items = d["items"]
    types = {i["type"] for i in items}
    print("types", types, "count", len(items), "todo", d["todo"])
    assert d["todo"] == sum(1 for i in items if i["state"] == "draft")
    ids = [i["id"] for i in items]
    assert any(i.startswith("TEST_") for i in ids), ids[:10]
    dates = [i["date"] or "" for i in items]
    assert dates == sorted(dates, reverse=True)
    for i in items:
        assert "_id" not in i
        assert i["state"] in ("draft", "signed")


# Documents nav counts
def test_documents_nav_doctor(doc):
    r = doc.get(f"{BASE_URL}/api/documents/nav")
    assert r.status_code == 200
    d = r.json()
    print(d)
    assert isinstance(d["todo"], int) and d["todo"] >= 1
    assert d["cabinet_name"]


# Secretary sees only receipts
def test_documents_secretary_only_receipts(sec):
    r = sec.get(f"{BASE_URL}/api/documents")
    assert r.status_code == 200
    items = r.json()["items"]
    print("sec items", len(items))
    assert all(i["type"] == "rec" for i in items)
    assert len(items) >= 1


def test_documents_nav_secretary(sec):
    r = sec.get(f"{BASE_URL}/api/documents/nav")
    assert r.status_code == 200
    print(r.json())
    assert r.json()["todo"] == 0


def test_documents_unauth():
    r = requests.get(f"{BASE_URL}/api/documents")
    assert r.status_code in (401, 403)


# Global search
@pytest.mark.parametrize("who", ["doc", "sec"])
def test_search_bah(who, request):
    s = request.getfixturevalue(who)
    r = s.get(f"{BASE_URL}/api/patients/mine", params={"q": "bah", "limit": 5})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    print(who, [(i.get("name"), i.get("phone_masked"), i.get("birth_date"), i.get("next_appointment")) for i in items])
    assert len(items) <= 5
    assert any("bah" in (i.get("name") or "").lower() for i in items)


def test_search_empty(doc):
    r = doc.get(f"{BASE_URL}/api/patients/mine", params={"q": "zzzz", "limit": 5})
    assert r.status_code == 200
    assert r.json()["items"] == []
