# Vérification étape C (boucle de la visite) : `python tests/test_clinic_loop.py` (aperçu, DEMO_MODE).
import json
import os
import random
import sys
import uuid
from datetime import datetime, timezone

import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
PWD = os.environ["SEED_USER_PASSWORD"]
R = []
MEDICAL = ("Glycémie", "Paracétamol", "Ibuprofène", "Doliprane", "0,95", "1,30", "g/L", "Fatigue", "motif_exam", "diagnosis")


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


def clean(txt):
    return not any(w in txt for w in MEDICAL)


def main():
    global T0
    T0 = datetime.now(timezone.utc).isoformat()
    d, sec, med = login("directeur.clinique@keneya.gn"), login("secretaire.clinique@keneya.gn"), login("medecin.clinique@keneya.gn")
    adm, lab, pha = login("administratrice.clinique@keneya.gn"), login("laboratoire.clinique@keneya.gn"), login("pharmacie.clinique@keneya.gn")
    d.put(f"{URL}/clinic/options", json={"modules": {"lab": True, "nursing": True, "pharmacy": True}})
    mm = next(m for m in d.get(f"{URL}/clinic/team").json()["members"] if m["email"] == "medecin.clinique@keneya.gn")
    pid = sec.post(f"{URL}/clinic/patients", json={"name": "TEST-C Patient", "phone": f"6{random.randint(10000000, 99999999)}", "idempotency_key": k()}).json()["id"]
    vid = sec.post(f"{URL}/clinic/visits", json={"patient_id": pid, "kind": "sans_rdv", "doctor_user_id": mm["user_id"], "idempotency_key": k()}).json()["id"]
    sec.post(f"{URL}/clinic/visits/{vid}/arrive")
    tn = db.clinic_visits.find_one({"id": vid})["tracking_number"]
    med.post(f"{URL}/clinic/visits/{vid}/start")
    med.put(f"{URL}/clinic/visits/{vid}/consult", json={"motif_exam": "Fatigue depuis 5 jours", "diagnosis": "Asthénie à préciser", "control": "", "report": ""})
    sent = med.post(f"{URL}/clinic/visits/{vid}/orders", json={"idempotency_key": k(), "lab": {"items": [{"name": "Glycémie à jeun"}], "clinical_info": "Fatigue"},
                                                                "rx": {"items": [{"name": "Paracétamol 1 g", "quantity": "2 boîtes"}, {"name": "Ibuprofène 400 mg", "quantity": "1 boîte"}]}}).json()
    rq = {x["service"]: x for x in med.get(f"{URL}/clinic/visits/{vid}/requests").json()["items"]}
    l1, l2 = rq["pharmacie"]["lines"][0]["id"], rq["pharmacie"]["lines"][1]["id"]
    rid = rq["pharmacie"]["id"]
    # 1. Équivalent : proposé, accepté (nouvelle version d'ordonnance), refusé, vu par la pharmacie.
    r = pha.post(f"{URL}/clinic/pharmacy/requests/{rid}/lines/{l1}/propose", json={"product": "Doliprane 1 g", "reason": "Rupture de stock"})
    check("1. Pharmacie : proposition d'équivalent envoyée", r.status_code == 200 and r.json()["lines"][0]["proposal"]["state"] == "pending", r.text[:200])
    pha.post(f"{URL}/clinic/pharmacy/requests/{rid}/lines/{l2}/propose", json={"product": "Ibuprofène 200 mg"})
    th = next(x for x in med.get(f"{URL}/clinic/threads").json()["items"] if x["id"] == rid)
    check("1. Médecin : proposition visible dans « Échanges »", len([p for p in th["proposals"] if p["state"] == "pending"]) == 2)
    check("1. Médecin alerté sans contenu médical", any(a.get("kind") == "equivalent" and clean(a["text"]) for a in med.get(f"{URL}/clinic/alerts").json()["items"]))
    r = pha.post(f"{URL}/clinic/requests/{rid}/lines/{l1}/equivalent", json={"decision": "accept"})
    check("1. Seul le médecin répond (pharmacie refusée)", r.status_code == 403, r.status_code)
    r = med.post(f"{URL}/clinic/requests/{rid}/lines/{l1}/equivalent", json={"decision": "accept"}).json()
    med.post(f"{URL}/clinic/requests/{rid}/lines/{l2}/equivalent", json={"decision": "keep"})
    rxs = list(db.prescriptions.find({"clinic_visit_id": vid}).sort("version", 1))
    check("1. Ordonnance : version 2 créée, version 1 conservée (remplacée)", len(rxs) == 2 and rxs[0]["status"] == "CANCELLED" and rxs[0]["superseded_by"] == rxs[1]["id"] and rxs[1]["version"] == 2)
    check("1. Demande pharmacie mise à jour (nouvelle version, produit accepté)", r["version"] == 2 and r["lines"][0]["name"] == "Doliprane 1 g" and r["prescription_id"] == rxs[1]["id"])
    pl = next(x for x in pha.get(f"{URL}/clinic/pharmacy/requests", params={"tab": "todo"}).json()["items"] if x["id"] == rid)
    check("1. La pharmacie voit « accepté » et « produit prescrit gardé »", pl["lines"][0]["proposal"]["state"] == "accepted" and pl["lines"][1]["proposal"]["state"] == "kept")
    check("1. Pharmacie prévenue, trace au journal", db.notifications.count_documents({"body": f"Réponse du médecin pour le patient {tn}"}) >= 2
          and db.clinic_audit.count_documents({"action": {"$in": ["Équivalent accepté", "Équivalent refusé, produit prescrit gardé"]}, "target": {"$regex": tn}, "at": {"$gte": T0}}) == 2)
    # 2. Attendre les services, puis résultat validé : retour médecin et alerte.
    med.post(f"{URL}/clinic/visits/{vid}/finish", json={"action": "wait"})
    q = next(x for x in med.get(f"{URL}/clinic/doctor/queue").json()["items"] if x["id"] == vid)
    check("2. Salle d'attente : « Services en cours » avec statut des demandes", q["status"] == "services_en_cours" and len(q["requests"]) == 2)
    lr = rq["labo"]["id"]
    lab.post(f"{URL}/clinic/requests/{lr}/status", json={"status": "en_cours"})
    ln = rq["labo"]["lines"][0]["id"]
    rows = [{"line_id": ln, "analyte": "Glycémie à jeun", "value": "0,95", "unit": "g/L", "ref_low": "0,70", "ref_high": "1,10"}]
    lab.put(f"{URL}/clinic/lab/requests/{lr}/results", json={"rows": rows})
    lab.post(f"{URL}/clinic/lab/requests/{lr}/validate", json={})
    check("2. Résultat validé : visite passée à « retour_medecin »", db.clinic_visits.find_one({"id": vid})["status"] == "retour_medecin")
    check("2. Alerte « Résultats prêts » (bouton Lire les résultats)", any(a.get("kind") == "results" and a["text"] == f"Résultats prêts pour le patient {tn}" for a in med.get(f"{URL}/clinic/alerts").json()["items"]))
    # 3. Correction : version 2 au médecin, version 1 consultable.
    rows[0]["value"] = "1,30"
    lab.post(f"{URL}/clinic/lab/requests/{lr}/correct", json={"rows": rows})
    res = med.get(f"{URL}/clinic/visits/{vid}/results").json()["items"][0]["versions"]
    check("3. Médecin : version 2 affichée, version 1 consultable", len(res) == 2 and res[-1]["version"] == 2 and res[-1]["rows"][0]["value"] == "1,30" and res[0]["rows"][0]["value"] == "0,95")
    med.post(f"{URL}/clinic/visits/{vid}/start")
    # 8. Contrôle dans l'agenda existant.
    c = med.post(f"{URL}/clinic/visits/{vid}/control", json={"days": 14, "motif": "Contrôle glycémie"}).json()["appointment"]
    a = db.appointments.find_one({"id": c["id"]})
    check("8. Rendez-vous de contrôle créé dans l'agenda (rattaché à la clinique)", a and a["type"] == "FOLLOW_UP" and a["clinic_id"] and a["status"] == "CONFIRMED" and a["patient_id"] == pid)
    dmy = "/".join(reversed(c["date"].split("-")))
    check("8. Secrétaire prévenue sans contenu médical", db.notifications.find_one({"body": f"Rendez-vous de contrôle le {dmy} pour le patient {tn}"}))
    # 4. Compte rendu : brouillon IA, ni imprimable ni partageable avant signature.
    r = med.post(f"{URL}/clinic/visits/{vid}/report", json={"use_ai": True}, timeout=120)
    ai_ok = r.status_code == 200
    if not ai_ok:
        r = med.post(f"{URL}/clinic/visits/{vid}/report", json={"use_ai": False})
    rep = r.json()["report"]
    check("4. Brouillon de compte rendu (assistant)" + ("" if ai_ok else " : assistant indisponible, brouillon manuel"), rep["status"] == "DRAFT" and len(rep["sections"]) == 7, r.text[:200])
    check("4. Non signé : impression refusée", med.get(f"{URL}/clinic/reports/{rep['id']}/print").status_code == 409)
    check("4. Non signé : remise au patient refusée", med.post(f"{URL}/clinic/reports/{rep['id']}/share").status_code == 409)
    secs = rep["sections"]
    secs[-1]["content"] = "Aucune"
    v2 = med.put(f"{URL}/clinic/reports/{rep['id']}", json={"sections": secs}).json()["report"]["version"]
    med.post(f"{URL}/clinic/reports/{rep['id']}/sign")
    check("4. Version enregistrée à chaque modification, puis signée", v2 == 2 and med.get(f"{URL}/clinic/reports/{rep['id']}/print").status_code == 200)
    check("4. Signé : plus modifiable", med.put(f"{URL}/clinic/reports/{rep['id']}", json={"sections": secs}).status_code == 409)
    check("4. Remise espace patient après signature, aucun SMS", med.post(f"{URL}/clinic/reports/{rep['id']}/share").status_code == 200 and not db.medical_reports.find_one({"id": rep["id"]})["hidden_from_patient"])
    docs = med.get(f"{URL}/documents").json()["items"]
    check("4. Compte rendu dans la page Documents (onglet Signés)", any(x["id"] == rep["id"] and x["state"] == "signed" for x in docs))
    # 5. Parti avant la fin.
    oi = sec.get(f"{URL}/clinic/visits/{vid}/open-items").json()
    check("5. Départ : ce qui reste ouvert (service et statut)", any(i["service"] == "pharmacie" for i in oi["items"]))
    check("5. Confirmation obligatoire", sec.post(f"{URL}/clinic/visits/{vid}/left-early", json={}).status_code == 400)
    r = sec.post(f"{URL}/clinic/visits/{vid}/left-early", json={"confirm": True}).json()
    f = db.clinic_followups.find_one({"visit_id": vid})
    check("5. Suivi « À suivre après départ » créé", r["visit"]["status"] == "parti_avant_la_fin" and f and f["items"])
    check("5. Médecin prévenu", any("parti avant la fin" in a["text"] for a in med.get(f"{URL}/clinic/alerts").json()["items"]))
    # 6 et 7. Aucun contenu médical pour secrétaire, administratrice, directeur ; aucun montant.
    bil = sec.get(f"{URL}/clinic/billing").json()
    mine = next(x for x in bil["items"] if x["visit_id"] == vid)
    resp = {"sec_open": oi, "sec_journey": sec.get(f"{URL}/clinic/visits/{vid}/journey").json(), "sec_follow": sec.get(f"{URL}/clinic/followups").json(),
            "sec_billing": bil, "adm_billing": adm.get(f"{URL}/clinic/billing").json(), "adm_dash": adm.get(f"{URL}/clinic/dashboard").json(),
            "dir_dash": d.get(f"{URL}/clinic/dashboard").json(), "dir_journey": d.get(f"{URL}/clinic/visits/{vid}/journey").json(),
            "sec_visits": sec.get(f"{URL}/clinic/visits").json()}
    bad = [k2 for k2, x in resp.items() if not clean(json.dumps(x, ensure_ascii=False))]
    check("6. Réponses secrétaire, administratrice, directeur sans contenu médical", not bad, bad)
    check("6. Résultats et compte rendu refusés à la secrétaire et à l'administratrice",
          all(s.get(f"{URL}/clinic/visits/{vid}/{p}").status_code == 403 for s in (sec, adm) for p in ("results", "report", "control")))
    txt = json.dumps(bil, ensure_ascii=False).lower()
    check("7. Récapitulatif de facturation sans aucun montant", not any(w in txt for w in ("gnf", "montant", "prix", "amount", "fee", "tarif")) and mine["summary"][:2] == ["Consultation", "1 analyse"])
    check("7. Médicament non délivré : visite « À vérifier »", mine["status"] == "a_verifier" and "Médicament non délivré" in mine["to_check"])
    ok = sec.post(f"{URL}/clinic/billing/{vid}", json={"status": "facture_ajustee"}).json()
    check("7. Statut « Facture ajustée » avec auteur et heure", ok["status_label"] == "Facture ajustée" and db.clinic_billing.find_one({"visit_id": vid})["by_name"])
    check("Directeur : pas de récapitulatif de facturation", d.get(f"{URL}/clinic/billing").status_code == 403)
    # Nettoyage des données de test.
    db.prescriptions.delete_many({"clinic_visit_id": vid})
    db.appointments.delete_many({"clinic_visit_id": vid})
    db.medical_reports.delete_many({"clinic_visit_id": vid})
    db.notifications.delete_many({"body": {"$regex": tn}})
    db.notifications.delete_many({"user_id": pid})
    for coll in ("clinic_visits", "clinic_requests", "clinic_dispatches", "clinic_consults", "clinic_vitals", "clinic_alerts", "clinic_followups", "clinic_billing"):
        db[coll].delete_many({"$or": [{"patient_id": pid}, {"visit_id": vid}, {"id": vid}]})
    db.users.delete_one({"_id": ObjectId(pid)})
    print(f"\n{sum(R)}/{len(R)} vérifications réussies.")
    sys.exit(0)


if __name__ == "__main__":
    main()
