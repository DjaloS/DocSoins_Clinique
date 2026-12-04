"""Comptes de démonstration : disponibles uniquement en aperçu, jamais sur docsoins.com."""
import os
import re

from fastapi import Request

DEMO_EMAILS = ("dr.diallo@keneya.gn", "secretariat@keneya.gn", "patient@keneya.gn",
               "directeur.clinique@keneya.gn", "administratrice.clinique@keneya.gn", "secretaire.clinique@keneya.gn",
               "medecin.clinique@keneya.gn", "infirmier.clinique@keneya.gn", "laboratoire.clinique@keneya.gn",
               "pharmacie.clinique@keneya.gn", "directeur.clinique2@keneya.gn", "secretaire.clinique2@keneya.gn", "admin.demo@keneya.gn")
PROD_DOMAIN = "docsoins.com"
PREVIEW_DOMAIN = "preview.emergentagent.com"
# Démo « Clinique Atlantique » (scripts/demo_atla.py) : aperçu seulement.
ATLA_TAG, ATLA_CLINIC_ID, ATLA_PASSWORD = "DEMO-ATLA", "DEMO-ATLA-CLINIQUE", "Atlantique2026"
ATLA_QUICK = [("Infirmier", "bah.infirmerie@atlantique.gn"), ("Laboratoire", "keita.labo@atlantique.gn"), ("Pharmacie", "sow.pharmacie@atlantique.gn"),
              ("Directeur", "kane@atlantique.gn"), ("Administratrice", "sylla@atlantique.gn"),
              ("Secrétariat Atlantique", "toure.secretariat@atlantique.gn"), ("Médecin Atlantique", "barry.medecin@atlantique.gn")]
ATLA_CABINET_ID = "DEMO-ATLA-CABINET"


def demo_enabled(request: Request | None = None) -> bool:
    # Réglage serveur DEMO_MODE, désactivé par défaut ; ne jamais l'activer en production.
    if os.environ.get("DEMO_MODE", "false").lower() != "true":
        return False
    # Base locale de l'aperçu uniquement : en production la base (gérée) est différente, donc démo coupée dès le 1er démarrage.
    if not re.match(r"^mongodb://(localhost|127\.0\.0\.1)(:\d+)?(/|$)", os.environ.get("MONGO_URL", "")):
        return False
    # Aperçu uniquement : l'adresse du site doit être celle de l'aperçu (jamais un domaine de production).
    if PREVIEW_DOMAIN not in os.environ.get("FRONTEND_URL", "").lower():
        return False
    hosts = [os.environ.get("FRONTEND_URL", "")]
    if request is not None:
        hosts += [request.headers.get("host", ""), request.headers.get("origin", ""), request.headers.get("x-forwarded-host", "")]
    hosts = [(h or "").lower() for h in hosts]
    preview = request is None or any(PREVIEW_DOMAIN in h for h in hosts[1:])
    return preview and not any(PROD_DOMAIN in h for h in hosts)
