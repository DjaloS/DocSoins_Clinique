# Test de rendu léger (sans capture) de l'écran de consultation clinique : `python tests/test_clinic_render.py`.
import asyncio
import os
import random
import uuid

import requests
from bson import ObjectId
from dotenv import load_dotenv
from playwright.async_api import async_playwright
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]
PWD = os.environ["SEED_USER_PASSWORD"]


def login(email):
    s = requests.Session()
    s.post(f"{BASE}/api/auth/login", json={"email": email, "password": PWD}, timeout=30)
    return s


async def main():
    sec, med = login("secretaire.clinique@keneya.gn"), login("medecin.clinique@keneya.gn")
    pid = sec.post(f"{BASE}/api/clinic/patients", json={"name": "TEST-R Rendu", "phone": f"6{random.randint(10000000, 99999999)}", "idempotency_key": str(uuid.uuid4())}).json()["id"]
    muid = str(db.users.find_one({"email": "medecin.clinique@keneya.gn"})["_id"])
    vid = sec.post(f"{BASE}/api/clinic/visits", json={"patient_id": pid, "kind": "sans_rdv", "doctor_user_id": muid, "idempotency_key": str(uuid.uuid4())}).json()["id"]
    ok = []
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1440, "height": 900})
        host = BASE.split("//")[1]
        await ctx.add_cookies([{"name": c.name, "value": c.value, "domain": host, "path": "/"} for c in med.cookies])
        page = await ctx.new_page()
        await page.goto(f"{BASE}/clinique?v=mes_patients")
        await page.wait_for_selector(f'[data-testid="queue-start-{vid}"]', timeout=20000)
        ok.append(("Salle d'attente affichée", True))
        await page.click(f'[data-testid="queue-start-{vid}"]')
        await page.wait_for_selector('[data-testid="consult-banner"]', timeout=15000)
        ok.append(("Bandeau patient", "TEST-R Rendu" in await page.inner_text('[data-testid="consult-patient-name"]')))
        ok.append(("Encadré allergie", "allergie" in (await page.inner_text('[data-testid="consult-allergy"]')).lower()))
        await page.click('[data-testid="consult-step-rx"]')
        await page.fill('[data-testid="lab-search-input"]', "gl")
        await page.wait_for_timeout(1200)
        first = await page.locator('[data-testid^="lab-search-item-"]').first.inner_text()
        ok.append(("« gl » : Glycémie en premier, mot en gras", first.startswith("Glycémie") and await page.locator('[data-testid^="lab-search-item-"] b').first.inner_text() == "Gl"))
        await page.fill('[data-testid="drug-search-input"]', "Zzproduit")
        await page.wait_for_selector('[data-testid="drug-add-offlist"]', timeout=5000)
        await page.click('[data-testid="drug-add-offlist"]')
        ok.append(("Médicament hors liste marqué « À préciser »", "À préciser par la pharmacie" in await page.inner_text('[data-testid="drug-item-0"]')))
        ok.append(("Barre d'envoi résumée", "médicament" in await page.inner_text('[data-testid="send-summary"]')))
        r = med.post(f"{BASE}/api/clinic/visits/{vid}/orders", json={"idempotency_key": str(uuid.uuid4()), "rx": {"renewals": 1, "dispense_internal": True, "items": [
            {"name": "Paracétamol 1 g", "form": "comprimé", "posology": "1 comprimé 3 fois par jour", "duration": "5 jours", "quantity": "1 boîte", "intakes": {"morning": 1, "noon": 1, "evening": 1}},
            {"name": "Zzproduit", "off_list": True}]}}).json()
        rid = r["prescription"]["id"]
        await page.goto(f"{BASE}/clinique?v=documents")
        await page.wait_for_selector(f'[data-testid="doc-row-{rid}"]', timeout=20000)
        row = await page.inner_text(f'[data-testid="doc-row-{rid}"]')
        ok.append(("Documents : « Signée et envoyée », Voir la consultation", "Signé et envoyé" in row and await page.locator(f'[data-testid="doc-consult-{rid}"]').count() == 1))
        async with page.expect_download(timeout=30000) as dl:
            await page.click(f'[data-testid="doc-view-{rid}"]')
            await page.wait_for_selector('[data-testid="doc-preview-page-1"]', timeout=30000)
            ok.append(("Ordonnance PDF affichée dans « Voir »", True))
            btn = page.locator('[data-testid="doc-preview-download"]')
            if await btn.count():
                await btn.first.click()
            else:
                raise RuntimeError("pas de bouton de téléchargement")
        path = "/tmp/clinic_rx.pdf"
        await (await dl.value).save_as(path)
        import fitz
        txt = "".join(pg.get_text() for pg in fitz.open(path))
        for label, needle in (("en-tête clinique", "Clinique de démonstration Kaloum"), ("médecin", "Mamadou"), ("spécialité", "Médecin"),
                              ("référence ORD", r["prescription"]["code"]), ("renouvellement", "Renouvelable 1 fois"), ("signature électronique", "Signé électroniquement le"),
                              ("code de vérification", "Code de vérification"), ("hors liste", "À préciser par la pharmacie"), ("moments", "Matin")):
            ok.append((f"PDF : {label}", needle in txt))
        db.prescriptions.delete_one({"id": rid})
        await b.close()
    for coll in ("clinic_visits", "clinic_requests", "clinic_consults"):
        db[coll].delete_many({"$or": [{"patient_id": pid}, {"visit_id": vid}]})
    db.users.delete_one({"_id": ObjectId(pid)})
    for n, v in ok:
        print("OK   " if v else "ÉCHEC", n)
    print(f"{sum(v for _, v in ok)}/{len(ok)} vérifications de rendu réussies.")


asyncio.run(main())
