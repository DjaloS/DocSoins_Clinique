"""Iteration 118 : lot 5 Mon cabinet, API modèles d'ordonnance (PATCH rename, POST used), profil médecin.
Lancer : cd /app/backend && python -m pytest tests/test_iter118_cabinet.py -v
Les modèles démo sont renommés puis remis à leur nom d'origine ; uses est remis à sa valeur initiale.
"""
import os

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def H(email):
    u = db.users.find_one({"email": email})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def doc():
    return H("dr.diallo@keneya.gn")


@pytest.fixture(scope="module")
def angine(doc):
    items = requests.get(f"{API}/drugs/templates", headers=doc).json()["items"]
    t = next(x for x in items if x["name"] == "Angine de l'adulte")
    raw = db.rx_templates.find_one({"id": t["id"]})
    yield t
    # Restauration : nom et compteur d'utilisation d'origine
    if "uses" in raw:
        db.rx_templates.update_one({"id": t["id"]}, {"$set": {"name": raw["name"], "uses": raw["uses"]}})
    else:
        db.rx_templates.update_one({"id": t["id"]}, {"$set": {"name": raw["name"]}, "$unset": {"uses": ""}})


# Liste des modèles : 3 modèles démo, sans _id, triés par nom
def test_list_templates(doc):
    r = requests.get(f"{API}/drugs/templates", headers=doc)
    assert r.status_code == 200
    items = r.json()["items"]
    names = [t["name"] for t in items]
    assert {"Angine de l'adulte", "Fièvre de l'adulte", "Renouvellement tension"} <= set(names)
    assert all("_id" not in t and t["items"] for t in items)


# Renommer (PATCH) puis GET : le nom change, puis remise du nom d'origine
def test_rename_and_restore(doc, angine):
    r = requests.patch(f"{API}/drugs/templates/{angine['id']}", headers=doc, json={"name": "TEST_Angine renommée"})
    assert r.status_code == 200 and r.json()["ok"] is True
    items = requests.get(f"{API}/drugs/templates", headers=doc).json()["items"]
    assert next(t for t in items if t["id"] == angine["id"])["name"] == "TEST_Angine renommée"
    r = requests.patch(f"{API}/drugs/templates/{angine['id']}", headers=doc, json={"name": "  Angine de l'adulte  "})
    assert r.status_code == 200
    assert db.rx_templates.find_one({"id": angine["id"]})["name"] == "Angine de l'adulte"


# Validation du nom (2 à 80 caractères)
@pytest.mark.parametrize("name", ["a", "x" * 81])
def test_rename_invalid(doc, angine, name):
    assert requests.patch(f"{API}/drugs/templates/{angine['id']}", headers=doc, json={"name": name}).status_code == 422


# Modèle inconnu : 404
def test_rename_unknown(doc):
    r = requests.patch(f"{API}/drugs/templates/inconnu-118", headers=doc, json={"name": "Inconnu"})
    assert r.status_code == 404


# Utilisation (POST used) : incrémente uses
def test_used_increments(doc, angine):
    before = db.rx_templates.find_one({"id": angine["id"]}).get("uses", 0)
    r = requests.post(f"{API}/drugs/templates/{angine['id']}/used", headers=doc)
    assert r.status_code == 200
    items = requests.get(f"{API}/drugs/templates", headers=doc).json()["items"]
    assert next(t for t in items if t["id"] == angine["id"])["uses"] == before + 1


# Rôles : patient / secrétariat / anonyme refusés
def test_roles(angine):
    for email in ("patient@keneya.gn", "secretariat@keneya.gn"):
        h = H(email)
        assert requests.patch(f"{API}/drugs/templates/{angine['id']}", headers=h, json={"name": "Pirate"}).status_code == 403
        assert requests.post(f"{API}/drugs/templates/{angine['id']}/used", headers=h).status_code == 403
    assert requests.patch(f"{API}/drugs/templates/{angine['id']}", json={"name": "Pirate"}).status_code == 401
    assert db.rx_templates.find_one({"id": angine["id"]})["name"] == "Angine de l'adulte"


# Fiche publique : pas de n° d'Ordre exposé
def test_public_profile_hides_onmg(doc):
    me = requests.get(f"{API}/doctors/me", headers=doc).json()
    r = requests.get(f"{API}/doctors/{me['id']}")
    if r.status_code == 404:  # médecin démo (is_demo) masqué de l'annuaire si SHOW_DEMO_DOCTORS != true : l'aperçu retombe sur /doctors/me
        pytest.skip("Médecin démo non public")
    pub = r.json()
    assert pub["name"] and "onmg_number" not in pub
    assert "signature_png" not in pub


# Méta du profil : spécialités officielles et villes
def test_meta():
    r = requests.get(f"{API}/doctors/meta")
    assert r.status_code == 200
    d = r.json()
    assert len(d["specialties"]) >= 4 and "Conakry" in d["cities"]
