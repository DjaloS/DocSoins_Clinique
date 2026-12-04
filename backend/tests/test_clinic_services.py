# Vérification A3 (laboratoire, soins, pharmacie) : `python tests/test_clinic_services.py` (aperçu, DEMO_MODE).
import os
import random
import sys
import uuid

import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
PWD = os.environ["SEED_USER_PASSWORD"]
R = []


def check(name, ok, info=""):
    ok = bool(ok)
    R.append(ok)
    print(("OK   " if ok else "ÉCHEC"), name, "" if ok else info)


def login(email):
    s = requests.Session()
    assert s.post(f"{URL}/auth/login", json={"email": email, "password": PWD}, timeout=30).status_code == 200, email
    return s


def k():
    return str(uuid.uuid4())


def main():
    d, sec, med = login("directeur.clinique@keneya.gn"), login("secretaire.clinique@keneya.gn"), login("medecin.clinique@keneya.gn")
    lab, inf, pha = login("laboratoire.clinique@keneya.gn"), login("infirmier.clinique@keneya.gn"), login("pharmacie.clinique@keneya.gn")
    d.put(f"{URL}/clinic/options", json={"modules": {"lab": True, "nursing": True, "pharmacy": True}})
    team = d.get(f"{URL}/clinic/team").json()["members"]
    mm = next(m for m in team if m["email"] == "medecin.clinique@keneya.gn")
    d.patch(f"{URL}/clinic/team/{mm['id']}", json={"specialty": "Pédiatre"})
    pid = sec.post(f"{URL}/clinic/patients", json={"name": "TEST-S Patient", "phone": f"6{random.randint(10000000, 99999999)}", "idempotency_key": k()}).json()["id"]
    vid = sec.post(f"{URL}/clinic/visits", json={"patient_id": pid, "kind": "sans_rdv", "doctor_user_id": mm["user_id"], "idempotency_key": k()}).json()["id"]
    # Soins infirmiers : constantes, la visite passe à « prepare ».
    r = inf.post(f"{URL}/clinic/nursing/visits/{vid}/vitals", json={"values": {"ta": "17/9", "temp": "39,2", "pouls": "88", "spo2": "97", "poids": "70", "taille": "175"}}).json()
    check("Constantes : IMC calculé et valeurs inhabituelles signalées", r["values"].get("imc") == "22.9" and "Température" in r["flags"] and "Tension" in r["flags"], r)
    check("Constantes : visite passée à « prepare »", db.clinic_visits.find_one({"id": vid})["status"] == "prepare")
    med.post(f"{URL}/clinic/visits/{vid}/start")
    body = {"idempotency_key": k(), "lab": {"items": [{"name": "Ionogramme sanguin (Na, K, Cl)"}, {"name": "Glycémie à jeun"}], "clinical_info": "Fatigue"},
            "care": {"items": [{"name": "Injection intramusculaire", "times": ["10:00", "16:00"]}]},
            "rx": {"items": [{"name": "Paracétamol 1 g", "quantity": "3 boîtes"}, {"name": "Produit Rare", "off_list": True, "quantity": "1 boîte"}]}}
    sent = med.post(f"{URL}/clinic/visits/{vid}/orders", json=body).json()
    rq = {x["service"]: x["id"] for x in med.get(f"{URL}/clinic/visits/{vid}/requests").json()["items"]}
    # 8. Spécialité sur l'ordonnance.
    doc = med.get(f"{URL}/prescriptions/{sent['prescription']['id']}/document").json()
    check("8. Spécialité de l'équipe sur l'ordonnance", doc["doctor"]["specialty"] == "Pédiatre", doc["doctor"].get("specialty"))
    # Laboratoire.
    ll = lab.get(f"{URL}/clinic/lab/requests").json()
    mine = next(x for x in ll["items"] if x["id"] == rq["labo"])
    check("Labo : renseignement clinique et tubes visibles", mine["clinical_info"] == "Fatigue" and any(li.get("tube_label") for li in mine["lines"]))
    lab.post(f"{URL}/clinic/requests/{rq['labo']}/status", json={"status": "en_cours"})
    l1, l2 = mine["lines"][0]["id"], mine["lines"][1]["id"]
    rows = [{"line_id": l1, "analyte": "Potassium", "value": "6,4", "unit": "mmol/L", "ref_low": "3,5", "ref_high": "5,0"},
            {"line_id": l2, "analyte": "Glycémie à jeun", "value": "0,95", "unit": "g/L", "ref_low": "0,70", "ref_high": "1,10"}]
    r = lab.put(f"{URL}/clinic/lab/requests/{rq['labo']}/results", json={"rows": rows}).json()
    check("Labo : drapeau « haut » automatique", r["results"][0]["flag"] == "haut" and r["results"][1]["flag"] == "")
    r = lab.post(f"{URL}/clinic/lab/requests/{rq['labo']}/validate", json={})
    check("1. Valeur critique : validation sans motif bloquée", r.status_code == 409 and r.json()["detail"]["code"] == "CRITICAL", r.status_code)
    al = med.get(f"{URL}/clinic/alerts").json()["items"]
    check("1. Médecin alerté (bandeau) sans contenu médical", any("Valeur critique" in a["text"] and "6,4" not in a["text"] and "Potassium" not in a["text"] for a in al))
    r = lab.post(f"{URL}/clinic/lab/requests/{rq['labo']}/validate", json={"critical_reason": "Médecin prévenu par téléphone"}).json()
    check("1. Validation avec motif : prête, visa nom et heure", r["status"] == "prete" and r["result_versions"][0]["visa_name"] and r["result_versions"][0]["visa_at"])
    rows[0]["value"] = "5,8"
    r = lab.post(f"{URL}/clinic/lab/requests/{rq['labo']}/correct", json={"rows": rows}).json()
    v = r["result_versions"]
    check("2. Correction : version 2 créée, version 1 conservée", len(v) == 2 and v[0]["rows"][0]["value"] == "6,4" and v[1]["rows"][0]["value"] == "5,8" and v[1]["corrected"], v)
    check("2. Médecin prévenu « Résultat rectifié »", any("Résultat rectifié" in a["text"] for a in med.get(f"{URL}/clinic/alerts").json()["items"]))
    check("2. Résultat imprimé avec la version", lab.get(f"{URL}/clinic/lab/requests/{rq['labo']}/print").json()["version"] == 2)
    # Soins.
    nr = next(x for x in inf.get(f"{URL}/clinic/nursing/requests").json()["items"] if x["id"] == rq["soins"])
    cl = nr["lines"][0]["id"]
    r = inf.post(f"{URL}/clinic/nursing/requests/{rq['soins']}/doses", json={"line_id": cl, "time": "10:00", "status": "non_fait"})
    check("4. Soin « non fait » sans motif refusé", r.status_code == 400, r.status_code)
    inf.post(f"{URL}/clinic/nursing/requests/{rq['soins']}/doses", json={"line_id": cl, "time": "10:00", "status": "fait"})
    r = inf.post(f"{URL}/clinic/nursing/requests/{rq['soins']}/doses", json={"line_id": cl, "time": "16:00", "status": "non_fait", "reason": "Refus du patient"}).json()
    check("Soins : prises visées (nom et heure), demande « partielle »", r["status"] == "partielle" and all(x["by_name"] and x["at"] for x in r["doses"]))
    # Pharmacie.
    ph = pha.get(f"{URL}/clinic/pharmacy/requests").json()
    pr = next(x for x in ph["items"] if x["id"] == rq["pharmacie"])
    a, b = pr["lines"][0]["id"], pr["lines"][1]["id"]
    r = pha.post(f"{URL}/clinic/pharmacy/requests/{rq['pharmacie']}/lines/{b}", json={"action": "deliver"})
    check("Pharmacie : hors liste exige une précision", r.status_code == 400)
    pha.post(f"{URL}/clinic/pharmacy/requests/{rq['pharmacie']}/lines/{b}", json={"action": "unavailable", "reason": "Produit non référencé"})
    r = pha.post(f"{URL}/clinic/pharmacy/requests/{rq['pharmacie']}/lines/{a}", json={"action": "partial", "quantity": 2}).json()
    check("3. Délivrance partielle : solde et barre", r["prescribed"] == 4 and r["delivered"] == 2 and r["remaining"] == 2 and r["progress"] == 50, (r["prescribed"], r["delivered"], r["progress"]))
    r = pha.post(f"{URL}/clinic/pharmacy/requests/{rq['pharmacie']}/close").json()
    check("3. Fin de délivrance : partielle avec visa", r["status"] == "partielle" and r["visa_name"])
    check("3. Ordonnance passée à PARTIAL", db.prescriptions.find_one({"id": sent["prescription"]["id"]})["status"] == "PARTIAL")
    sec_uid = str(db.users.find_one({"email": "secretaire.clinique@keneya.gn"})["_id"])
    n = db.notifications.find_one({"user_id": sec_uid}, sort=[("created_at", -1)])
    check("3. Secrétaire prévenue sans contenu médical", n and "partielle" in n["body"] and "Paracétamol" not in n["body"])
    check("3. Onglets : clôturée comptée", pha.get(f"{URL}/clinic/pharmacy/requests", params={"tab": "closed"}).json()["counts"]["closed"] >= 1)
    # 5. Chaque service ne voit que sa partie.
    bad = [(s, path) for s, path in ((pha, "/clinic/lab/requests"), (pha, "/clinic/nursing/requests"), (lab, "/clinic/pharmacy/requests"),
                                     (lab, "/clinic/nursing/requests"), (inf, "/clinic/lab/requests"), (inf, "/clinic/pharmacy/requests"),
                                     (sec, "/clinic/lab/requests"), (sec, "/clinic/pharmacy/requests"), (sec, "/clinic/nursing/requests"),
                                     (inf, f"/clinic/visits/{vid}/consult"), (pha, f"/clinic/visits/{vid}/consult"), (lab, f"/clinic/patients/{pid}/dossier"))
           if s.get(f"{URL}{path}").status_code != 403]
    check("5. Accès croisés refusés (12 appels en 403)", not bad, bad)
    check("5. Labo ne peut pas lire la demande pharmacie", lab.get(f"{URL}/clinic/lab/requests/{rq['pharmacie']}").status_code == 403)
    # 6 et 7. Module coupé.
    d.put(f"{URL}/clinic/options", json={"modules": {"lab": False}})
    menus = [m["key"] for m in lab.get(f"{URL}/clinic/me").json()["menus"]]
    check("6. Labo coupé : espace en 403 et menu masqué", lab.get(f"{URL}/clinic/lab/requests").status_code == 403 and "laboratoire" not in menus, menus)
    r = sec.post(f"{URL}/clinic/visits", json={"patient_id": pid, "kind": "labo_externe", "idempotency_key": k()})
    check("7. « Labo seul » impossible module coupé", r.status_code == 403, r.status_code)
    d.put(f"{URL}/clinic/options", json={"modules": {"lab": True}})
    d.patch(f"{URL}/clinic/team/{mm['id']}", json={"specialty": "Médecin généraliste"})
    db.prescriptions.delete_many({"clinic_visit_id": vid})
    for coll in ("clinic_visits", "clinic_requests", "clinic_dispatches", "clinic_consults", "clinic_vitals", "clinic_alerts"):
        db[coll].delete_many({"$or": [{"patient_id": pid}, {"visit_id": vid}]})
    db.users.delete_one({"_id": ObjectId(pid)})
    print(f"\n{sum(R)}/{len(R)} vérifications réussies.")
    sys.exit(0)


if __name__ == "__main__":
    main()
