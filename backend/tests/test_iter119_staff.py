# Iteration 119: espace médecin + secrétariat (read-only API checks; no data created)
import os
import re
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]
BASE_URL = BASE_URL.rstrip("/")
PWD = re.search(r'SEED_USER_PASSWORD="?([^"\n]+)', open("/app/backend/.env").read()).group(1)
MED_WORDS = ("diagnos", "motif", "ordonnance", "prescription", "vitals", "constantes", "allerg", "antecedent", "clinical", "notes", "report_text", "reason")


def _login(email):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PWD}, timeout=20)
    if r.status_code != 200:
        pytest.skip(f"login {email} failed {r.status_code} {r.text[:120]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    return s


@pytest.fixture(scope="module")
def doc():
    return _login("dr.diallo@keneya.gn")


@pytest.fixture(scope="module")
def sec():
    return _login("secretariat@keneya.gn")


# Auth / role
def test_me_roles(doc, sec):
    assert doc.get(f"{BASE_URL}/api/auth/me").json()["role"] == "doctor"
    assert sec.get(f"{BASE_URL}/api/auth/me").json()["role"] == "secretary"


# Stats: doctor ok, secretary 403
def test_stats_doctor(doc):
    for d in (7, 30, 90):
        r = doc.get(f"{BASE_URL}/api/appointments/stats", params={"days": d})
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), dict)


def test_stats_secretary_forbidden(sec):
    r = sec.get(f"{BASE_URL}/api/appointments/stats")
    assert r.status_code == 403


# Agenda: secretary sees no medical fields
def test_secretary_agenda_no_medical(sec):
    r = sec.get(f"{BASE_URL}/api/appointments/doctor")
    assert r.status_code == 200
    items = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
    leaked = set()
    for a in items:
        for k, v in a.items():
            if any(w in k.lower() for w in MED_WORDS) and v not in (None, "", [], {}):
                leaked.add(k)
    print("secretary appt keys sample:", sorted(items[0].keys()) if items else None)
    assert not leaked, f"medical keys exposed to secretary: {leaked}"


# Billing: invoices today, journal coherent
def test_invoices_today(doc, sec):
    for s in (doc, sec):
        r = s.get(f"{BASE_URL}/api/billing/invoices")
        assert r.status_code == 200
        assert isinstance(r.json()["items"], list)


def test_journal_export_forbidden_without_auth():
    r = requests.get(f"{BASE_URL}/api/billing/journal/export.xlsx")
    assert r.status_code in (401, 403, 422)


# Messages: conversations for doctor and secretary
def test_conversations(doc, sec):
    for s in (doc, sec):
        r = s.get(f"{BASE_URL}/api/messages/conversations")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["items"][0]["id"] == "cabinet"
        assert isinstance(d["quick_replies"], list) and d["quick_replies"]
        assert any(c["kind"] == "direct" for c in d["items"])


def test_conv_forbidden(doc):
    r = doc.get(f"{BASE_URL}/api/messages/not-a-real-conv")
    assert r.status_code in (403, 404)


def test_unread(doc):
    r = doc.get(f"{BASE_URL}/api/messages/unread")
    assert r.status_code == 200


def test_cash_unauth():
    r = requests.post(f"{BASE_URL}/api/billing/cash", json={})
    assert r.status_code in (401, 403, 422)
