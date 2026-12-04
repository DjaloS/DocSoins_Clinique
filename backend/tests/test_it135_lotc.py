# Lot C regression (DEMO-ATLA preview): team journal format, delegation sentences on both endpoints, lists, demo visits, notifications.
# Tokens: python3 /app/tests/gen_atla_tokens.py -> /tmp/atla_tokens.json
import json
import os
import re

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0]
TOK_PATH = "/tmp/atla_tokens.json"


def sess(email):
    if not os.path.exists(TOK_PATH):
        pytest.skip("tokens missing")
    t = json.load(open(TOK_PATH))[email]
    s = requests.Session()
    s.cookies.set("access_token", t["access"]); s.cookies.set("refresh_token", t["refresh"])
    return s


@pytest.fixture(scope="module")
def kane():
    return sess("kane@atlantique.gn")


# Journal : une phrase + heure, regroupement ×n
def test_journal_shape(kane):
    r = kane.get(f"{BASE_URL}/api/clinic/direction/team/journal", params={"limit": 10})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items
    for x in items:
        assert re.fullmatch(r"\d{2}/\d{2} \d{2} h \d{2}", x["when"])
        assert isinstance(x["count"], int) and x["count"] >= 1


# Délégation : même phrase depuis /direction/delegation et /team/delegation, état remis
@pytest.mark.parametrize("path", ["/api/clinic/direction/delegation", "/api/clinic/team/delegation"])
def test_delegation_sentence(kane, path):
    d = kane.get(f"{BASE_URL}/api/clinic/direction/team").json()["delegation"]
    d0 = {k: d[k] for k in ("team", "lists", "journeys")}
    try:
        assert kane.put(f"{BASE_URL}{path}", json={**d0, "journeys": not d0["journeys"]}).status_code == 200
        top = kane.get(f"{BASE_URL}/api/clinic/direction/team/journal", params={"limit": 1}).json()["items"][0]
        verb = "a retiré « Suivre les parcours » à " if d0["journeys"] else "a activé « Suivre les parcours » pour "
        assert verb in top["target"], top
        assert top["target"].startswith("Dr Kane ")
    finally:
        assert kane.put(f"{BASE_URL}{path}", json=d0).status_code == 200
    d2 = kane.get(f"{BASE_URL}/api/clinic/direction/team").json()["delegation"]
    assert {k: d2[k] for k in d0} == d0


# Listes de la clinique (lecture)
@pytest.mark.parametrize("kind", ["lab", "panel", "care"])
def test_lists_read(kane, kind):
    r = kane.get(f"{BASE_URL}/api/clinic/lists/{kind}")
    assert r.status_code == 200
    assert isinstance(r.json()["items"], list)


# C4 : visites de démonstration visibles au secrétariat
def test_demo_visits_present():
    s = sess("toure.secretariat@atlantique.gn")
    r = s.get(f"{BASE_URL}/api/clinic/visits")
    assert r.status_code == 200
    data = r.json()
    items = data.get("items", data) if isinstance(data, dict) else data
    names = {v["patient_name"]: v for v in items}
    assert {"Démo Minuit", "Démo Retard", "Démo Départ"} <= set(names)
    assert names["Démo Minuit"]["yesterday"] is True
    assert names["Démo Départ"]["status"] == "termine"


# Cloche : lecture des notifications
def test_notifications_mine():
    s = sess("barry.medecin@atlantique.gn")
    r = s.get(f"{BASE_URL}/api/notifications/mine")
    assert r.status_code == 200
    assert "unread" in r.json() and isinstance(r.json()["items"], list)
