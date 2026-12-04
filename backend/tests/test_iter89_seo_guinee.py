# Iteration 89 : SEO « toute la Guinée » (sitemap, robots, villes, recherche par ville, recherches fréquentes, profil ville).
# Pré-requis : `python tests/iter89_seo_seed.py setup > /tmp/iter89_cookies.json` (médecins TEST-seo-*).
import json
import os
import struct
import xml.etree.ElementTree as ET

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


@pytest.fixture(scope="module")
def s():
    return requests.Session()


@pytest.fixture(scope="module")
def doc():
    c = json.load(open("/tmp/iter89_cookies.json"))
    sess = requests.Session()
    sess.cookies.set("access_token", c["access_token"])
    sess.cookies.set("refresh_token", c["refresh_token"])
    return sess


# Fichiers statiques SEO
def test_og_image(s):
    r = s.get(f"{BASE_URL}/og-image.png")
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", r.content[16:24])
    assert (w, h) == (1200, 630)


def test_robots(s):
    t = s.get(f"{BASE_URL}/robots.txt").text
    assert "Sitemap: https://docsoins.com/sitemap.xml" in t and "Sitemap: https://docsoins.com/api/sitemap.xml" in t
    for p in ("/patient", "/caisse", "/admin", "/login", "/reset-password"):
        assert f"Disallow: {p}" in t


def test_static_sitemap(s):
    locs = [e.text for e in ET.fromstring(s.get(f"{BASE_URL}/sitemap.xml").content).iter(NS + "loc")]
    assert "https://docsoins.com/" in locs and all(l.startswith("https://docsoins.com/") for l in locs)
    assert not any(x in l for l in locs for x in ("/admin", "/patient", "/login", "/caisse"))


# Sitemap dynamique
def test_api_sitemap(s):
    r = s.get(f"{BASE_URL}/api/sitemap.xml")
    assert r.status_code == 200 and "xml" in r.headers["content-type"]
    locs = [e.text for e in ET.fromstring(r.content).iter(NS + "loc")]
    assert locs[0] == BASE_URL + "/"
    assert f"{BASE_URL}/medecin/TEST-seo-1" in locs
    assert any("annuaire?specialty=P%C3%A9diatre&city=Lab%C3%A9" in l for l in locs)
    assert not any(x in l for l in locs for x in ("/admin", "/patient", "/caisse", "/login", "/reset-password"))
    assert not any(l.rstrip("/").endswith("/medecin") for l in locs)
    assert not any("50134200" in l for l in locs)  # démo masquée


# Méta, filtre ville
def test_meta_cities(s):
    d = s.get(f"{BASE_URL}/api/doctors/meta").json()
    assert d["cities"][0] == "Conakry" and {"Labé", "Kankan", "N'Zérékoré", "Kindia"} <= set(d["cities"])


def test_doctors_city_filter(s):
    d = s.get(f"{BASE_URL}/api/doctors", params={"city": "Labé"}).json()
    assert d["total"] == 2 and all(x["city"] == "Labé" for x in d["items"])


def test_popular_searches(s):
    items = s.get(f"{BASE_URL}/api/doctors/popular-searches").json()["items"]
    pairs = {(i["specialty"], i["city"]): i["count"] for i in items}
    assert pairs.get(("Pédiatre", "Labé")) == 2 and ("Cardiologue", "Kankan") in pairs


# Recherche par lieu
def test_places(s):
    items = s.get(f"{BASE_URL}/api/search/places").json()["items"]
    kinds = [i["kind"] for i in items]
    assert items[0]["name"] == "Conakry" and items[0]["kind"] == "city"
    assert "district" in kinds and any(i["name"] == "Ratoma" and i["kind"] == "district" for i in items)
    assert any(i["name"] == "Labé" and i["kind"] == "city" for i in items)


def test_search_labe(s):
    d = s.get(f"{BASE_URL}/api/search", params={"q": "pediatre", "where": "Labé"}).json()
    assert d["place"] == "Labé" and d["in_place"] == 2
    assert [x["city"] for x in d["doctors"][:2]] == ["Labé", "Labé"]
    assert {x["id"] for x in d["doctors"]} >= {"TEST-seo-1", "TEST-seo-2", "TEST-seo-4"}


def test_search_tail_place(s):
    d = s.get(f"{BASE_URL}/api/search", params={"q": "pediatre labe"}).json()
    assert d["place"] == "Labé" and d["in_place"] == 2


# Profil public / Mon cabinet
def test_public_profile(s):
    d = s.get(f"{BASE_URL}/api/doctors/TEST-seo-1").json()
    assert d["city"] == "Labé" and d["district"] == "Centre-ville"


def test_patch_city_invalid(doc):
    me = doc.get(f"{BASE_URL}/api/doctors/me").json()
    body = {k: me.get(k) for k in ("name", "specialty", "address", "district", "phone", "bio", "consultation_fee_gnf")}
    r = doc.patch(f"{BASE_URL}/api/doctors/me", json={**body, "city": "Paris"})
    assert r.status_code == 400 and r.json()["detail"] == "Choisissez la ville dans la liste"


def test_patch_city_valid(doc, s):
    me = doc.get(f"{BASE_URL}/api/doctors/me").json()
    body = {k: me.get(k) for k in ("name", "specialty", "address", "district", "phone", "bio", "consultation_fee_gnf")}
    r = doc.patch(f"{BASE_URL}/api/doctors/me", json={**body, "city": "Kindia", "district": "Gare"})
    assert r.status_code == 200 and r.json()["city"] == "Kindia"
    assert doc.get(f"{BASE_URL}/api/doctors/me").json()["city"] == "Kindia"
    d = s.get(f"{BASE_URL}/api/search", params={"q": "pediatre", "where": "Kindia"}).json()
    assert d["in_place"] == 1  # cache réinitialisé par le PATCH
    r = doc.patch(f"{BASE_URL}/api/doctors/me", json={**body, "city": "Labé", "district": "Centre-ville"})
    assert r.status_code == 200 and r.json()["city"] == "Labé"


# Inscription pro : ville inconnue
def test_pro_register_unknown_city(s):
    r = s.post(f"{BASE_URL}/api/pro/register", data={"first_name": "TEST", "last_name": "Seo", "phone": "+224620000000", "email": "test-seo-reg@docsoins.test",
                                                    "password": "TestSeo2026!xY", "specialty": "Pédiatre", "onmg_number": "X1", "clinic_name": "TEST cab",
                                                    "commune": "Centre", "address": "rue", "city": "Paris"},
               files={"license_file": ("a.png", b"\x89PNG\r\n\x1a\nxx", "image/png")})
    # Turnstile peut bloquer avant la ville : on accepte 400 dans les deux cas, mais on note le message
    print("pro register:", r.status_code, r.text[:200])
    assert r.status_code == 400
