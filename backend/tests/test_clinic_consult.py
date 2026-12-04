# Vérification étape C (consultation, prescription, demandes de service) : `python tests/test_clinic_consult.py` (aperçu, DEMO_MODE).
import os
import random
import threading
import uuid

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
import sys  # noqa: E402
sys.path.insert(0, "/app/backend")
from security import encrypt_json  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
PWD = os.environ["SEED_USER_PASSWORD"]
R = []


def check(name, ok, info=""):
    R.append(ok)
    print(("OK   " if ok else "ÉCHEC"), name, info if not ok else "")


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
    phone = f"6{random.randint(10000000, 99999999)}"
    pid = sec.post(f"{URL}/clinic/patients", json={"name": "TEST-C Patient Allergique", "phone": phone, "idempotency_key": k()}).json()["id"]
    db.patient_records.update_one({"patient_id": pid}, {"$set": {"patient_id": pid, "fields.allergies": encrypt_json(["Pénicilline"]), "is_test_c": True}}, upsert=True)
    med_uid = str(db.users.find_one({"email": "medecin.clinique@keneya.gn"})["_id"])
    vid = sec.post(f"{URL}/clinic/visits", json={"patient_id": pid, "kind": "sans_rdv", "doctor_user_id": med_uid, "idempotency_key": k()}).json()["id"]
    q = med.get(f"{URL}/clinic/doctor/queue").json()["items"]
    check("Salle d'attente du médecin : visite présente avec numéro", any(v["id"] == vid and v["tracking_number"] for v in q))
    check("Démarrer la consultation : en_consultation", med.post(f"{URL}/clinic/visits/{vid}/start").json().get("status") == "en_consultation")
    c = med.get(f"{URL}/clinic/visits/{vid}/consult").json()
    check("Bandeau : allergie en évidence", c["allergies"] == ["Pénicilline"], c.get("allergies"))

    items = med.get(f"{URL}/clinic/catalog/lab", params={"q": "gl"}).json()["items"]
    check("1. « gl » propose Glycémie en premier", items and items[0]["name"].startswith("Glycémie"), [i["name"] for i in items[:3]])
    items2 = med.get(f"{URL}/clinic/catalog/lab", params={"q": "GLYCE"}).json()["items"]
    check("1. Sans accent ni casse (« GLYCE »)", items2 and items2[0]["name"].startswith("Glycémie"))
    drugs = med.get(f"{URL}/clinic/catalog/drug", params={"q": "palu"}).json()["items"]
    check("Recherche médicament par usage (« palu »)", any("Coartem" in x["name"] for x in drugs))
    amox = med.get(f"{URL}/clinic/catalog/drug", params={"q": "amox"}).json()["items"][0]
    care = med.get(f"{URL}/clinic/catalog/care", params={"q": "nebul"}).json()["items"][0]
    body = {"idempotency_key": k(), "lab": {"items": [{"name": items[0]["name"], "tube": items[0]["tube"]}, {"name": "Créatinine"}], "priority": "urgente", "note": "Patient à jeun"},
            "care": {"items": [{"name": care["name"], "times": care["times"]}]},
            "rx": {"items": [{"name": amox["name"], "penicillin": True, "form": "gélule", "posology": amox["posology"], "duration": "7 jours", "quantity": "2 boîtes",
                             "intakes": {"morning": 2, "noon": 2, "evening": 2, "bedtime": 0}}, {"name": "Produit Inconnu X", "off_list": True}],
                   "dispense_internal": True, "renewals": 2}}
    inf.post(f"{URL}/clinic/visits/{vid}/vitals", json={"values": {"poids": "68", "ta": "12/8"}})
    r = med.post(f"{URL}/clinic/visits/{vid}/orders", json=body)
    check("3. Amoxicilline + allergie pénicilline : envoi bloqué", r.status_code == 409 and r.json()["detail"]["code"] == "ALLERGY", r.status_code)
    r = med.post(f"{URL}/clinic/visits/{vid}/orders", json={**body, "allergy_override": "n'importe quoi"})
    check("3. Confirmation sans motif valable refusée", r.status_code == 400, r.status_code)
    body["allergy_override"] = "Allergie ancienne non confirmée"
    out = []
    ths = [threading.Thread(target=lambda: out.append(med.post(f"{URL}/clinic/visits/{vid}/orders", json=body))) for _ in range(2)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    reqs = med.get(f"{URL}/clinic/visits/{vid}/requests").json()["items"]
    check("4. Deux clics rapides : une demande par service (3)", len(reqs) == 3 and sorted(x["service"] for x in reqs) == ["labo", "pharmacie", "soins"], [x.status_code for x in out])
    aud = [a["action"] for a in db.clinic_audit.find({"clinic_id": "DEMO-CLINIQUE-A", "action": "Alerte allergie confirmée"})]
    check("3. Motif de confirmation journalisé", len(aud) >= 1)
    rxp = out[0].json().get("prescription") or {}
    doc = med.get(f"{URL}/prescriptions/{rxp.get('id')}/document").json()
    it = doc.get("items") or [{}]
    check("Ordonnance signée DocSoins créée (ORD-)", (rxp.get("code") or "").startswith("ORD-") and doc.get("code") == rxp.get("code"))
    check("Ordonnance : médecin, spécialité, adresse de la clinique", doc["doctor"]["name"] and doc["doctor"]["specialty"] and "Kaloum" in doc["clinic"]["name"] and "Conakry" in doc["clinic"]["address"], (doc.get("doctor"), doc.get("clinic")))
    check("Ordonnance : poids, renouvellement, matin midi soir coucher, quantité", doc.get("patient_weight") == "68" and doc.get("renewals") == 2
          and it[0]["intakes"] == {"morning": 2, "noon": 2, "evening": 2, "bedtime": 0} and it[0]["boxes"] == 2, (doc.get("patient_weight"), doc.get("renewals"), it[0]))
    check("Ordonnance : hors liste « À préciser par la pharmacie »", it[1]["off_catalog"] and it[1]["instructions"] == "À préciser par la pharmacie")
    dl = med.get(f"{URL}/documents").json()["items"]
    row = next((x for x in dl if x["id"] == rxp.get("id")), {})
    check("Page Documents : signée et envoyée, lien consultation", row.get("sent") and row.get("clinic_visit_id") == vid and row.get("state") == "signed", row)
    ph = pha.get(f"{URL}/clinic/requests", params={"service": "pharmacie"}).json()["items"]
    mine = next(x for x in ph if x["visit_id"] == vid)
    check("Pharmacie : référence de l'ordonnance signée", mine.get("prescription_code") == rxp.get("code"))
    check("2. Pharmacie : médicament inconnu « hors liste » à préciser", any(li["off_list"] and li["name"] == "Produit Inconnu X" for li in mine["lines"]))
    check("5. Pharmacie ne voit pas les analyses (403)", pha.get(f"{URL}/clinic/requests", params={"service": "labo"}).status_code == 403)
    check("5. Labo ne voit pas l'ordonnance (403)", lab.get(f"{URL}/clinic/requests", params={"service": "pharmacie"}).status_code == 403)
    check("5. Infirmiers : soins oui, labo et pharmacie non", inf.get(f"{URL}/clinic/requests", params={"service": "soins"}).status_code == 200
          and inf.get(f"{URL}/clinic/requests", params={"service": "labo"}).status_code == 403
          and inf.get(f"{URL}/clinic/requests", params={"service": "pharmacie"}).status_code == 403)
    check("5. Labo : uniquement ses demandes", all(x["service"] == "labo" for x in lab.get(f"{URL}/clinic/requests", params={"service": "labo"}).json()["items"]))
    rl = next(x for x in reqs if x["service"] == "labo")
    lab.post(f"{URL}/clinic/requests/{rl['id']}/status", json={"status": "en_cours"})
    r = med.post(f"{URL}/clinic/requests/{rl['id']}/cancel")
    check("7. Annuler une demande en cours : refusé", r.status_code == 409, r.json().get("detail"))
    rs = next(x for x in reqs if x["service"] == "soins")
    check("7. Annuler une demande reçue : accepté", med.post(f"{URL}/clinic/requests/{rs['id']}/cancel").json().get("status") == "annulee")
    lab.post(f"{URL}/clinic/requests/{rl['id']}/comments", json={"text": "Échantillon hémolysé"})
    th = med.get(f"{URL}/clinic/threads").json()
    check("Échanges : commentaire du labo non lu chez le médecin", th["unread"] >= 1 and th["items"][0]["unread"])
    n = db.notifications.find_one({"user_id": med_uid, "title": "Nouveau commentaire"}, sort=[("created_at", -1)])
    check("Notification sans donnée médicale", n and "hémolysé" not in n["body"] and "patient" in n["body"])
    d.put(f"{URL}/clinic/options", json={"modules": {"lab": False}})
    r = med.post(f"{URL}/clinic/visits/{vid}/orders", json={"idempotency_key": k(), "lab": {"items": [{"name": "Créatinine"}]}}).json()
    nlab = len([x for x in med.get(f"{URL}/clinic/visits/{vid}/requests").json()["items"] if x["service"] == "labo"])
    check("6. Labo coupé : aucune demande labo, analyses à imprimer", nlab == 1 and r["printed"].get("labo") and not r["sent"], r)
    d.put(f"{URL}/clinic/options", json={"modules": {"lab": True}})
    check("Terminer et patient suivant", med.post(f"{URL}/clinic/visits/{vid}/finish", json={"action": "next"}).json()["visit"]["status"] == "termine")
    # Nettoyage des données de test.
    db.prescriptions.delete_many({"clinic_visit_id": vid})
    for coll in ("clinic_visits", "clinic_requests", "clinic_dispatches", "clinic_consults", "clinic_vitals"):
        db[coll].delete_many({"$or": [{"patient_id": pid}, {"visit_id": vid}]})
    db.patient_records.delete_many({"is_test_c": True})
    db.users.delete_one({"_id": __import__("bson").ObjectId(pid)})
    print(f"\n{sum(R)}/{len(R)} vérifications réussies.")


if __name__ == "__main__":
    main()
