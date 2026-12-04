# Vérification A1a (mode Clinique) : `python tests/test_clinic_mode.py` (aperçu seulement, nettoie ses données à la fin).
import hashlib
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
API = "http://localhost:8001/api"
PWD = "TestClinique2026!"
results = []


def check(name, ok, info=""):
    results.append(ok)
    print(("OK   " if ok else "ÉCHEC"), name, info)


def tok(email):
    u = db.users.find_one({"email": email})
    return {"Authorization": "Bearer " + create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0))}


def invite(cid, email, name, roles):
    t = secrets.token_urlsafe(16)
    db.clinic_invites.insert_one({"id": str(uuid.uuid4()), "clinic_id": cid, "email": email, "name": name, "roles": roles, "status": "PENDING",
                                  "token_hash": hashlib.sha256(t.encode()).hexdigest(), "is_test": True,
                                  "created_at": datetime.now(timezone.utc).isoformat(),
                                  "expires_at": (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat()})
    return t


def set_mode(on):
    db.app_settings.update_one({"_id": "global"}, {"$set": {"clinic_mode_enabled": on}})


def cleanup():
    ids = [c["id"] for c in db.clinic_tenants.find({"is_test": True}, {"id": 1})]
    for coll in ("clinic_members", "clinic_invites", "clinic_audit"):
        db[coll].delete_many({"clinic_id": {"$in": ids}})
    db.clinic_tenants.delete_many({"is_test": True})
    db.users.delete_many({"email": {"$regex": r"^test-clinique-.*@docsoins\.test$"}})
    db.users.update_many({"active_clinic_id": {"$in": ids}}, {"$unset": {"active_clinic_id": ""}})


def main():
    import subprocess
    subprocess.run([sys.executable, "/app/backend/tests/test_accounts.py"], capture_output=True)
    cleanup()
    doc_h, sec_h = tok("test-medecin@docsoins.test"), tok("test-secretaire@docsoins.test")
    patient_id = str(db.users.find_one({"email": "test-patient@docsoins.test"})["_id"])

    # 1. Interrupteur désactivé : aucun changement pour un médecin existant.
    set_mode(False)
    r = requests.get(f"{API}/clinic/me", headers=doc_h).json()
    check("1. Interrupteur coupé : /clinic/me = enabled false", r == {"enabled": False}, r)
    check("1. Interrupteur coupé : routes clinique en 404", requests.get(f"{API}/clinic/team", headers=doc_h).status_code == 404)
    check("1. Interrupteur coupé : espace médecin inchangé (/documents 200)", requests.get(f"{API}/documents", headers=doc_h).status_code == 200)

    # 2. Deux cliniques de test.
    set_mode(True)
    now = datetime.now(timezone.utc).isoformat()
    A, B = str(uuid.uuid4()), str(uuid.uuid4())
    for cid, name, city in ((A, "TEST-Clinique Alpha", "Conakry"), (B, "TEST-Clinique Beta", "Dakar")):
        db.clinic_tenants.insert_one({"id": cid, "name": name, "address": "Rue test", "city": city, "country": "Guinée", "timezone": "Africa/Conakry",
                                      "phone": "", "status": "ACTIVE", "modules": {"lab": True}, "options": {}, "is_test": True, "created_at": now})
    for cid, email in ((A, "test-clinique-dira@docsoins.test"), (B, "test-clinique-dirb@docsoins.test")):
        t = invite(cid, email, "Directeur " + email[14:18], ["directeur"])
        r = requests.post(f"{API}/clinic-invite/{t}/accept", json={"password": PWD})
        check(f"2. Invitation directeur acceptée ({email})", r.status_code == 200, r.text[:120])
    t = invite(A, "test-clinique-seca@docsoins.test", "Secrétaire Alpha", ["secretaire"])
    requests.post(f"{API}/clinic-invite/{t}/accept", json={"password": PWD})
    t = invite(A, "test-medecin@docsoins.test", "Dr TEST-Medecin Bah", ["medecin"])
    check("2. Médecin existant rejoint Alpha (même compte)", requests.post(f"{API}/clinic-invite/{t}/accept", json={}, headers=doc_h).status_code == 200)
    da, dbh, sa = tok("test-clinique-dira@docsoins.test"), tok("test-clinique-dirb@docsoins.test"), tok("test-clinique-seca@docsoins.test")
    ta = requests.get(f"{API}/clinic/team", headers=da).json()
    tb = requests.get(f"{API}/clinic/team", headers=dbh).json()
    emails_a = {m["email"] for m in ta["members"]}
    emails_b = {m["email"] for m in tb["members"]}
    check("2. Alpha ne voit que ses membres", emails_a == {"test-clinique-dira@docsoins.test", "test-clinique-seca@docsoins.test", "test-medecin@docsoins.test"}, emails_a)
    check("2. Beta ne voit que ses membres", emails_b == {"test-clinique-dirb@docsoins.test"}, emails_b)
    mb = tb["members"][0]["id"]
    r = requests.patch(f"{API}/clinic/team/{mb}", json={"active": False}, headers=da)
    check("2. Alpha ne peut pas modifier un membre de Beta (404)", r.status_code == 404, r.status_code)
    aud_b = requests.get(f"{API}/clinic/audit", headers=dbh).json()["items"]
    check("2. Journal de Beta sans action d'Alpha", all("Alpha" not in (i["user_name"] + i["target"]) and "dira" not in i["target"] for i in aud_b))

    # 3. Secrétaire : 403 sur le contenu médical.
    r = requests.get(f"{API}/clinic/patients/{patient_id}/dossier", headers=sa)
    check("3. Secrétaire clinique : dossier médical 403", r.status_code == 403, r.json().get("detail"))
    r = requests.get(f"{API}/records/{patient_id}", headers=sec_h)
    check("3. Secrétaire cabinet existante : /records 403", r.status_code == 403, r.json().get("detail"))
    r = requests.get(f"{API}/clinic/team", headers=sa)
    check("3. Secrétaire : écran Équipe refusé (403)", r.status_code == 403, r.json().get("detail"))

    # 4. Module Laboratoire coupé dans Alpha seulement.
    requests.patch(f"{API}/clinic/team/{mb}", json={"roles": ["directeur", "laboratoire"]}, headers=dbh)
    menus = lambda h: [m["key"] for m in requests.get(f"{API}/clinic/me", headers=h).json()["menus"]]  # noqa: E731
    check("4. Avant : menu Laboratoire visible (médecin Alpha)", "laboratoire" in menus(doc_h))
    r = requests.put(f"{API}/clinic/options", json={"modules": {"lab": False}}, headers=da)
    check("4. Directeur Alpha coupe le Laboratoire", r.status_code == 200 and r.json()["modules"]["lab"] is False)
    check("4. Après : menu Laboratoire masqué dans Alpha", "laboratoire" not in menus(doc_h), menus(doc_h))
    check("4. Après : menu Laboratoire toujours visible dans Beta", "laboratoire" in menus(dbh), menus(dbh))

    # 5. Journal : chaque action avec son auteur.
    items = requests.get(f"{API}/clinic/audit", headers=da).json()["items"]
    acts = {(i["action"], i["user_name"]) for i in items}
    print("     Journal Alpha :", sorted(acts))
    need = {("Options modifiées", "Directeur dira"), ("Accès refusé", "Secrétaire Alpha"), ("Invitation acceptée", "Dr TEST-Medecin Bah")}
    check("5. Journal Alpha : actions avec auteur et rôle", need <= acts and all(i["user_name"] and "at" in i for i in items))
    check("5. Journal non modifiable (aucune route DELETE)", requests.delete(f"{API}/clinic/audit", headers=da).status_code == 405)

    cleanup()
    set_mode(False)
    print(f"\n{sum(results)}/{len(results)} vérifications réussies ; données de test supprimées, interrupteur remis sur désactivé.")


if __name__ == "__main__":
    main()
