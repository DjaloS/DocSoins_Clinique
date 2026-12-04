# Vérifications A1a (routes admin avec vraie session) et A1b (visites) : `python tests/test_clinic_a1b.py` (aperçu, DEMO_MODE).
import os
import sys
import threading
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
PWD = os.environ["SEED_USER_PASSWORD"]
results = []


def check(name, ok, info=""):
    results.append(ok)
    print(("OK   " if ok else "ÉCHEC"), name, info)


def login(email):
    s = requests.Session()
    r = s.post(f"{URL}/auth/login", json={"email": email, "password": PWD}, timeout=30)
    assert r.status_code == 200, (email, r.status_code, r.text[:200])
    return s


def main():
    day = datetime.now(ZoneInfo("Africa/Conakry"))
    iso, yymmdd = day.strftime("%Y-%m-%d"), day.strftime("%y%m%d")
    # Remise à zéro des visites de démonstration du jour (aperçu seulement).
    db.clinic_visits.delete_many({"clinic_id": {"$in": ["DEMO-CLINIQUE-A", "DEMO-CLINIQUE-B"]}, "date": iso})
    db.counters.delete_many({"_id": {"$regex": f"^clinic_visit:DEMO-CLINIQUE-.:{yymmdd}$"}})
    db.appointments.delete_many({"is_test_a1b": True})

    print("== A1a : routes admin avec une vraie session (connexion /auth/login) ==")
    adm = login("admin.demo@keneya.gn")
    r = adm.put(f"{URL}/admin/clinic-mode", json={"enabled": False})
    check("a. Admin coupe l'interrupteur", r.status_code == 200 and r.json()["enabled"] is False, r.status_code)
    check("a. Interrupteur coupé : /clinic/visits 404", login("secretaire.clinique@keneya.gn").get(f"{URL}/clinic/visits").status_code == 404)
    r = adm.put(f"{URL}/admin/clinic-mode", json={"enabled": True})
    check("a. Admin active l'interrupteur", r.status_code == 200 and r.json()["enabled"] is True)
    name = f"TEST-A1a Clinique {uuid.uuid4().hex[:4]}"
    r = adm.post(f"{URL}/admin/clinic-mode/clinics", json={"name": name, "city": "Labé", "address": "Centre", "timezone": "Africa/Conakry"})
    check("a. Admin crée une clinique", r.status_code == 200 and r.json()["name"] == name, r.text[:120])
    cid = r.json()["id"]
    r = adm.post(f"{URL}/admin/clinic-mode/clinics/{cid}/director", json={"email": f"test-dir-{cid[:6]}@docsoins.test", "name": "Directeur Test"})
    check("a. Admin invite le directeur (directeur et administrateur)", r.status_code == 200 and r.json()["roles"] == ["directeur", "administratrice"], r.text[:120])
    r = adm.post(f"{URL}/admin/clinic-mode/clinics/{cid}/director", json={"email": "autre@docsoins.test", "name": "Autre"})
    check("a. Deuxième invitation directeur refusée tant qu'une est en attente", r.status_code == 409, r.status_code)
    st = adm.get(f"{URL}/admin/clinic-mode").json()
    c = next(x for x in st["clinics"] if x["id"] == cid)
    check("a. Liste admin : clinique avec 1 invitation en attente", c["pending_invites"] == 1)
    logs = list(db.admin_audit_logs.find({"action_type": {"$in": ["CLINIC_MODE", "CLINIC_CREATE", "CLINIC_INVITE"]}}).sort("created_at", -1).limit(4))
    check("a. Journal admin : actions tracées", {"CLINIC_CREATE", "CLINIC_INVITE", "CLINIC_MODE"} <= {l["action_type"] for l in logs})
    sec_doc = login("secretariat@keneya.gn")
    check("a. Secrétaire non admin : routes admin refusées (403)", sec_doc.get(f"{URL}/admin/clinic-mode").status_code == 403)
    db.clinic_invites.delete_many({"clinic_id": cid})
    db.clinic_audit.delete_many({"clinic_id": cid})
    db.clinic_tenants.delete_one({"id": cid})

    print("== A1b : visites ==")
    sa, sb = login("secretaire.clinique@keneya.gn"), login("secretaire.clinique2@keneya.gn")
    login("directeur.clinique2@keneya.gn").put(f"{URL}/clinic/options", json={"modules": {"lab": True}})
    pat = db.users.find_one({"email": "patient@keneya.gn"})
    doc = db.doctors.find_one({"user_id": str(db.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"])})
    appt = {"id": f"TEST-A1B-{uuid.uuid4().hex[:6]}", "doctor_id": doc["id"], "patient_id": str(pat["_id"]), "patient_name": pat["name"],
            "date": iso, "start_time": "23:50", "status": "CONFIRMED", "is_test_a1b": True}
    db.appointments.insert_one(dict(appt))
    v = next((x for x in sa.get(f"{URL}/clinic/visits").json()["items"] if x["appointment_id"] == appt["id"]), None)
    check("Rendez-vous de l'agenda existant : visite « à venir »", v and v["status"] == "a_venir", v and v["status"])
    check("Secrétaire : aucun motif dans la réponse", v and "motif" not in v)
    out = []
    ths = [threading.Thread(target=lambda: out.append(sa.post(f"{URL}/clinic/visits/{v['id']}/arrive"))) for _ in range(2)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    nums = {r.json().get("tracking_number") for r in out if r.status_code == 200}
    check("1. Deux clics simultanés sur « Marquer arrivé » : un seul numéro", len(nums) == 1 and all(r.status_code == 200 for r in out), [(r.status_code, r.json().get("tracking_number")) for r in out])
    num_a = nums.pop() if nums else None
    # Clinique B : patient sans rendez-vous, recherche d'abord (téléphone exact).
    other = db.users.find_one({"role": "patient", "phone": {"$regex": r"^\+224"}, "_id": {"$ne": pat["_id"]}})
    found = sb.get(f"{URL}/clinic/patients/search", params={"q": other["phone"]}).json()["items"]
    check("Recherche par téléphone avant création", any(u["id"] == str(other["_id"]) for u in found))
    if found and found[0].get("ds_code"):
        check("Recherche par DS-ID", any(u["id"] == str(other["_id"]) for u in sb.get(f"{URL}/clinic/patients/search", params={"q": found[0]["ds_code"]}).json()["items"]))
    key = str(uuid.uuid4())
    r1 = sb.post(f"{URL}/clinic/visits", json={"patient_id": str(other["_id"]), "kind": "labo_externe", "idempotency_key": key})
    r2 = sb.post(f"{URL}/clinic/visits", json={"patient_id": str(other["_id"]), "kind": "labo_externe", "idempotency_key": key})
    check("Idempotence : même clé envoyée deux fois = une seule visite", r1.status_code == 200 and r2.status_code == 200 and r1.json()["id"] == r2.json()["id"], (r1.status_code, r2.status_code))
    num_b = r1.json().get("tracking_number")
    check(f"2. Séquence par clinique : {yymmdd}-001 dans les deux", num_a == f"{yymmdd}-001" and num_b == f"{yymmdd}-001", (num_a, num_b))
    # Transition interdite.
    vb = r1.json()["id"]
    sb.post(f"{URL}/clinic/visits/{vb}/status", json={"status": "services_en_cours"})
    sb.post(f"{URL}/clinic/visits/{vb}/status", json={"status": "termine"})
    r = sb.post(f"{URL}/clinic/visits/{vb}/status", json={"status": "arrive"})
    check("3. Transition interdite termine vers arrive refusée", r.status_code == 409, (r.status_code, r.json().get("detail")))
    r = sb.post(f"{URL}/clinic/visits/{vb}/status", json={"status": "en_consultation"})
    check("3. Transition interdite termine vers en_consultation refusée", r.status_code == 409, r.json().get("detail"))
    # Seconde visite active.
    r = sa.post(f"{URL}/clinic/visits", json={"patient_id": str(pat["_id"]), "kind": "labo_externe", "idempotency_key": str(uuid.uuid4())})
    check("4. Patient déjà présent : seconde visite active refusée", r.status_code == 409, r.json().get("detail"))
    r = sb.post(f"{URL}/clinic/visits/{vb}/status", json={"status": "parti"})
    check("Départ enregistré (termine vers parti)", r.status_code == 200 and r.json()["status"] == "parti")
    hist = r.json()["history"]
    check("Historique : heure, auteur et rôle à chaque changement", all(h["at"] and h["by_name"] and h["role"] for h in hist) and len(hist) == 4, len(hist))
    # Ticket.
    t = sa.get(f"{URL}/clinic/visits/{v['id']}/ticket").json()
    check("5. Ticket : bon numéro, clinique, date, heure", t.get("tracking_number") == num_a and t.get("clinic_name") == "Clinique de démonstration Kaloum" and t.get("date") and " h " in t.get("time", ""), t)
    # Isolation et contenu médical.
    check("Clinique A ne voit pas la visite de B (404)", sa.get(f"{URL}/clinic/visits/{vb}/ticket").status_code == 404)
    check("Secrétaire clinique : dossier médical 403", sa.get(f"{URL}/clinic/patients/{pat['_id']}/dossier").status_code == 403)
    aud = [a["action"] for a in db.clinic_audit.find({"clinic_id": "DEMO-CLINIQUE-B"}).sort("at", -1).limit(10)]
    check("Journal : création, arrivée, statuts, refus", {"Visite créée", "Patient marqué arrivé", "Statut de visite modifié", "Changement de statut refusé"} <= set(aud))
    db.appointments.delete_many({"is_test_a1b": True})
    print(f"\n{sum(results)}/{len(results)} vérifications réussies.")


if __name__ == "__main__":
    sys.exit(main())
