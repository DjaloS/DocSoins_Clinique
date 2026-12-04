# Iteration 130 : régressions lecture seule DEMO-ATLA (pharmacie onglets, noms en forme Titre, libellés de visite)
import json
import os
import sys

import pytest
import requests

sys.path.insert(0, "/app/backend")
from clinic_permissions import VISIT_LABELS, title_name  # noqa: E402

BASE_URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
TOK = json.load(open("/tmp/atla_tokens.json")) if os.path.exists("/tmp/atla_tokens.json") else None


def client(email):
    if not TOK:
        pytest.skip("python3 /app/tests/gen_atla_tokens.py d'abord")
    s = requests.Session()
    s.cookies.set("access_token", TOK[email]["access"])
    return s


# Libellés serveur : plus de « Retour médecin » ni « Services en cours »
def test_visit_labels():
    assert VISIT_LABELS["retour_medecin"] == "Retour des services"
    assert VISIT_LABELS["services_en_cours"] == "En attente des services"


# Pharmacie : « Délivrées » ne compte que les délivrées, « Non délivrées » à part
def test_pharmacy_tabs_separated():
    s = client("sow.pharmacie@atlantique.gn")
    closed = s.get(f"{BASE_URL}/api/clinic/pharmacy/requests", params={"tab": "closed", "limit": 50}).json()
    none = s.get(f"{BASE_URL}/api/clinic/pharmacy/requests", params={"tab": "none", "limit": 50}).json()
    assert all(i["status"] == "delivree" for i in closed["items"])
    assert all(i["status"] == "non_faite" for i in none["items"])
    assert closed["tabs"]["closed"] == closed["total"] and none["tabs"]["none"] == none["total"]


# Noms en forme Titre côté serveur (labo, pharmacie) — attendu par la correction (4)
@pytest.mark.parametrize("email,path", [("keita.labo@atlantique.gn", "/api/clinic/lab/requests"), ("sow.pharmacie@atlantique.gn", "/api/clinic/pharmacy/requests")])
def test_service_lists_title_names(email, path):
    items = client(email).get(f"{BASE_URL}{path}", params={"limit": 50}).json()["items"]
    raw = [i["patient_name"] for i in items if i["patient_name"] != title_name(i["patient_name"])]
    assert not raw, f"noms non mis en forme Titre : {raw}"
