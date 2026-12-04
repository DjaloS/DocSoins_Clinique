"""Garde-fou permanent : les logos de paiement et l'identité DocSoins ne doivent jamais disparaître de l'accueil."""
import hashlib
import os
import re
from pathlib import Path

import httpx
import pytest

ROOT = Path("/app")
PUBLIC = ROOT / "frontend/public"
BACKUP = ROOT / "assets-backup"
LOGOS = ["orange-money.png", "mtn-momo.png", "paycard.png"]
BRAND = ["favicon.svg", "favicon.png", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png"]


def _base_url() -> str:
    env = (ROOT / "frontend/.env").read_text()
    return re.search(r"^REACT_APP_BACKEND_URL=(.+)$", env, re.M).group(1).strip().strip('"').rstrip("/")


@pytest.mark.parametrize("name", LOGOS)
def test_payment_logo_file_present_and_identical_to_backup(name):
    f, b = PUBLIC / "logos" / name, BACKUP / "logos" / name
    assert f.is_file() and f.stat().st_size > 1000, f"Logo manquant : {f}"
    assert b.is_file(), f"Copie de sauvegarde manquante : {b}"
    assert hashlib.sha256(f.read_bytes()).hexdigest() == hashlib.sha256(b.read_bytes()).hexdigest(), f"Logo modifié : {name}"


@pytest.mark.parametrize("name", BRAND)
def test_brand_file_present(name):
    assert (PUBLIC / name).is_file(), f"Fichier DocSoins manquant : {name}"
    assert (BACKUP / "brand" / name).is_file(), f"Copie de sauvegarde manquante : {name}"


def test_hero_photo_present_and_backed_up():
    f, b = PUBLIC / "hero-patiente-medecin-detouree.webp", BACKUP / "photos" / "hero-patiente-medecin-detouree.webp"
    assert f.is_file() and b.is_file(), "Photo d'accueil détourée ou sa sauvegarde manquante"
    assert f.read_bytes()[8:12] == b"WEBP" and f.read_bytes() == b.read_bytes()
    hero = (ROOT / "frontend/src/components/landing/Hero.jsx").read_text()
    assert "hero-patiente-medecin-detouree.webp" in hero
    assert "mask-image" not in hero.lower() and "maskImage" not in hero and "hero-reminder-card" not in hero, "La photo doit rester nette, sans masque ni carte par-dessus"
    from PIL import Image
    im = Image.open(f)
    assert im.mode == "RGBA" and im.getpixel((2, 2))[3] == 0, "La photo d'accueil doit garder sa transparence"
    for old in ("hero-patiente-medecin.webp", "hero-patiente-medecin.jpg"):
        assert not (PUBLIC / old).exists(), f"Ancienne photo encore présente : {old}"


def test_homepage_references_all_payment_logos():
    src = (ROOT / "frontend/src/components/landing/Sections.jsx").read_text()
    for key in ("ORANGE_MONEY", "MTN_MOMO", "PAYCARD", "CASH"):
        assert key in src, f"Carte de paiement absente de l'accueil : {key}"
    assert "/logos/" in src


@pytest.mark.parametrize("name", LOGOS)
def test_payment_logo_served_as_image(name):
    r = httpx.get(f"{_base_url()}/logos/{name}", timeout=20, follow_redirects=True)
    assert r.status_code == 200, f"{name} : HTTP {r.status_code}"
    assert r.headers.get("content-type", "").startswith("image/"), f"{name} n'est pas servi comme image ({r.headers.get('content-type')})"
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n", f"{name} : contenu non PNG"


def test_service_worker_never_caches_html_as_image():
    sw = (PUBLIC / "service-worker.js").read_text()
    assert 'startsWith("image/")' in sw, "Le service worker doit refuser de garder une page HTML à la place d'une image"
    assert "c.addAll(" not in sw, "Le pré-cache doit être fichier par fichier (un fichier manquant bloquerait les mises à jour)"


if __name__ == "__main__":
    raise SystemExit(pytest.main([os.path.abspath(__file__), "-q"]))
