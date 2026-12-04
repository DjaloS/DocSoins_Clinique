# Iter 86 : téléphone du cabinet +224 (G) et jauge de complétude (H). Restaure TEST-doctor à la fin.
import os
import subprocess
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]
API = f"{BASE_URL}/api"
AMINATA = "d6347612-2ebc-40d7-9ffa-14bc92d5a583"


def _token():
    out = subprocess.run(["python", "tests/test_accounts.py", "token", "doctor"], cwd="/app/backend", capture_output=True, text=True).stdout
    return out.strip().splitlines()[-1]


@pytest.fixture(scope="module")
def s():
    ss = requests.Session()
    ss.headers.update({"Authorization": f"Bearer {_token()}"})
    me = ss.get(f"{API}/doctors/me").json()
    ss.orig = me
    yield ss
    # restauration complète
    subprocess.run(["python", "/tmp/backup.py", "restore"], cwd="/app/backend")


def _body(s, **kw):
    o = s.orig
    b = {"name": o["name"], "specialty": o["specialty"], "secondary_specialties": o.get("secondary_specialties") or [],
         "onmg_number": o.get("onmg_number"), "address": o.get("address"), "district": o.get("district"), "phone": o.get("phone"),
         "languages": o.get("languages") or [], "bio": o.get("bio"), "consultation_fee_gnf": o.get("consultation_fee_gnf") or 0}
    b.update(kw)
    return b


# G : normalisation du téléphone
@pytest.mark.parametrize("raw", ["622123456", "+224622123456", "+224 622 12 34 56", "224622123456"])
def test_phone_formats(s, raw):
    r = s.patch(f"{API}/doctors/me", json=_body(s, phone=raw))
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+224 622 12 34 56"
    assert s.get(f"{API}/doctors/me").json()["phone"] == "+224 622 12 34 56"


def test_phone_invalid(s):
    r = s.patch(f"{API}/doctors/me", json=_body(s, phone="12345"))
    assert r.status_code == 400
    assert r.json()["detail"] == "Téléphone du cabinet au format +224 6XX XX XX XX"


def test_phone_empty_allowed_and_missing(s):
    r = s.patch(f"{API}/doctors/me", json=_body(s, phone=""))
    assert r.status_code == 200 and r.json()["phone"] is None
    v = s.get(f"{API}/doctors/visibility/me").json()
    ph = [m for m in v["missing"] if m["key"] == "phone"]
    assert ph and ph[0]["link"] == "/medecin?v=cabinet&s=profil"
    assert ph[0]["label"] == "Téléphone du cabinet (+224)"


# H : jauge, bloquants en premier
def test_completion_structure(s):
    v = s.get(f"{API}/doctors/visibility/me").json()
    c = v["completion"]
    assert isinstance(c["percent"], int) and 0 <= c["percent"] <= 100
    flags = [m["blocking"] for m in c["missing"]]
    assert flags == sorted(flags, reverse=True), flags
    links = {m["key"]: m["link"] for m in c["missing"]}
    if "fee" in links:
        assert links["fee"].endswith("s=tarifs")
    if "slots" in links:
        assert links["slots"].endswith("s=horaires")
    if "signature" in links:
        assert links["signature"].endswith("s=signature")
    done = 9 - len(c["missing"])
    assert c["percent"] == round(100 * done / 9)


def test_phone_set_removes_from_gauge(s):
    s.patch(f"{API}/doctors/me", json=_body(s, phone="622123456"))
    v = s.get(f"{API}/doctors/visibility/me").json()
    assert "phone" not in [m["key"] for m in v["missing"]]
    assert "phone" not in [m["key"] for m in v["completion"]["missing"]]


def test_aminata_grandfathered_listed():
    d = requests.get(f"{API}/doctors?limit=50").json()
    assert AMINATA in [x["id"] for x in d["items"]]
    assert requests.get(f"{API}/doctors/{AMINATA}").status_code == 200


def test_test_doctor_never_listed():
    d = requests.get(f"{API}/doctors?limit=50").json()
    assert "TEST-doctor" not in [x["id"] for x in d["items"]]
