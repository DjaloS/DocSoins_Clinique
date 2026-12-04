# Vérification formule CLINIQUE et mode Clinique : `python tests/test_clinic_billing.py` (aperçu, DEMO_MODE).
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
URL = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
PWD = os.environ["SEED_USER_PASSWORD"]
EMAIL = "secretaire.clinique2@keneya.gn"
R = []
LOOP = asyncio.new_event_loop()


def check(name, ok, info=""):
    R.append(bool(ok))
    print(("OK   " if ok else "ÉCHEC"), name, "" if ok else info)


def login(email):
    s = requests.Session()
    r = s.post(f"{URL}/auth/login", json={"email": email, "password": PWD}, timeout=30)
    return s if r.status_code == 200 else None


def sub(uid, days, plan="CLINIQUE"):
    exp = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    db.subscriptions.update_one({"user_id": uid}, {"$set": {"user_id": uid, "plan_name": plan, "status": "ACTIVE", "price_gnf": 600000, "expires_at": exp}}, upsert=True)


def main():
    owner, cid = str(ObjectId()), f"TEST-CLIN-{uuid.uuid4().hex[:6]}"
    u = db.users.find_one({"email": EMAIL})
    prev_active = u.get("active_clinic_id")
    db.clinic_tenants.insert_one({"id": cid, "name": "TEST Clinique facturation", "city": "Conakry", "status": "ACTIVE", "modules": {}, "options": {},
                                  "owner_user_id": owner, "billing": {"mode": "subscription"}, "created_at": datetime.now(timezone.utc).isoformat()})
    db.clinic_members.insert_one({"id": f"{cid}-m", "clinic_id": cid, "user_id": str(u["_id"]), "name": u.get("name"), "email": EMAIL, "roles": ["directeur"], "status": "ACTIVE"})
    db.users.update_one({"_id": u["_id"]}, {"$set": {"active_clinic_id": cid}})
    s, extra_uids, made = login(EMAIL), [], []
    try:
        plans = requests.get(f"{URL}/v1/subscriptions/plans", timeout=30).json()
        pl = {x["id"]: x for x in plans["items"]}
        flags = {k: pl[k].get("clinic_access") for k in ("CABINET", "CLINIQUE")}
        check("Formules : clinic_access seulement pour CLINIQUE", flags == {"CABINET": False, "CLINIQUE": True}, flags)
        check("Migration : toutes les cliniques ont un statut de facturation", db.clinic_tenants.count_documents({"billing": {"$exists": False}}) == 0)
        check("Démo : clinique de démonstration toujours accessible", (login("directeur.clinique@keneya.gn").get(f"{URL}/clinic/me").json()).get("clinic_access"))
        # Sans abonnement.
        me = s.get(f"{URL}/clinic/me").json()
        check("Sans abonnement : groupe Clinique masqué (clinic_access faux)", me.get("clinic_access") is False and not me.get("clinics"), me)
        check("Sans abonnement : routes Clinique refusées (403)", s.get(f"{URL}/clinic/team").status_code == 403)
        # Actif, fin dans 3 jours : bannière.
        sub(owner, 3)
        me = s.get(f"{URL}/clinic/me").json()
        check("Abonnement actif : accès et bannière 7 jours avant", me.get("clinic_access") and me["billing"]["state"] == "active" and me["billing"]["days_left"] < 7, me.get("billing"))
        # Limite de praticiens.
        db.clinic_members.insert_many([{"id": f"{cid}-d{i}", "clinic_id": cid, "user_id": f"TEST-{i}", "roles": ["medecin"], "status": "ACTIVE"} for i in range(10)])
        r = s.post(f"{URL}/clinic/team/invite", json={"email": "test-limite@docsoins.test", "name": "TEST Limite", "roles": ["medecin"]})
        check("Limite : 11e praticien refusé avec message clair", r.status_code == 409 and "Limite atteinte" in r.json()["detail"] and "10" in r.json()["detail"], r.text[:200])
        # Grâce : expiré depuis 2 jours, tout reste utilisable.
        sub(owner, -2)
        me = s.get(f"{URL}/clinic/me").json()
        r = s.put(f"{URL}/clinic/options", json={"timezone": "Africa/Conakry"})
        check("Grâce : état « grace » et écriture encore possible", me["billing"]["state"] == "grace" and r.status_code == 200, (me.get("billing"), r.status_code, r.text[:150]))
        # Lecture seule : expiré depuis 10 jours.
        sub(owner, -10)
        r = s.put(f"{URL}/clinic/options", json={"timezone": "Africa/Conakry"})
        check("Lecture seule : lecture permise, écriture refusée (403), rien supprimé",
              s.get(f"{URL}/clinic/team").status_code == 200 and r.status_code == 403 and "lecture seule" in r.json()["detail"]
              and db.clinic_members.count_documents({"clinic_id": cid}) == 11, r.text[:150])
        # Pilote (admin) : sans paiement, date de fin facultative.
        adm = login("admin.demo@keneya.gn")
        if adm:
            r = adm.put(f"{URL}/admin/clinic-mode/clinics/{cid}/billing", json={"mode": "pilot"})
            check("Pilote sans date : clinique active malgré l'abonnement expiré", r.status_code == 200 and r.json()["billing"]["state"] == "active"
                  and s.put(f"{URL}/clinic/options", json={"timezone": "Africa/Conakry"}).status_code == 200, r.text[:150])
            past = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%d")
            r = adm.put(f"{URL}/admin/clinic-mode/clinics/{cid}/billing", json={"mode": "pilot", "pilot_until": past})
            check("Pilote terminé : retour à la lecture seule", r.json()["billing"]["state"] == "read_only", r.text[:150])
        else:
            check("Pilote : session admin de démonstration disponible", False)
        # Membres couverts par la clinique, sans abonnement personnel.
        from subscription_lock import activate, assert_subscription
        from fastapi import HTTPException
        doc = str(ObjectId())
        extra_uids.append(doc)
        db.clinic_tenants.update_one({"id": cid}, {"$set": {"billing.mode": "pilot", "billing.pilot_until": None}})
        db.clinic_members.insert_one({"id": f"{cid}-doc", "clinic_id": cid, "user_id": doc, "roles": ["medecin"], "status": "ACTIVE"})
        sub(doc, -30, "CABINET")

        async def go():
            fake = {"_id": ObjectId(doc), "role": "doctor"}
            await assert_subscription(fake, "/api/clinic/visits")
            try:
                await assert_subscription(fake, "/api/patients/mine")
                personal = False
            except HTTPException:
                personal = True
            payer = str(ObjectId())
            extra_uids.append(payer)
            await activate(payer, "CLINIQUE", 1, {"name": "TEST Clinique souscrite", "address": "Rue 1", "city": "Kindia"})
            await activate(payer, "CLINIQUE", 1, None)
            return personal, payer
        personal, payer = LOOP.run_until_complete(go())
        check("Médecin invité couvert par la clinique, fonctions personnelles selon son propre abonnement", personal)
        cs = list(db.clinic_tenants.find({"owner_user_id": payer}))
        made += [c["id"] for c in cs]
        m = db.clinic_members.find_one({"clinic_id": cs[0]["id"], "user_id": payer}) if cs else None
        check("Souscription CLINIQUE : clinique créée une seule fois, payeur directeur et administrateur",
              len(cs) == 1 and cs[0]["name"] == "TEST Clinique souscrite" and cs[0]["city"] == "Kindia" and m and {"directeur", "administratrice"} <= set(m["roles"]))
        # Essai gratuit en libre-service.
        from auth import create_access_token
        tu = db.users.find_one({"email": "test-clinique-forfait@docsoins.com"})
        tuid = str(tu["_id"])
        extra_uids.append(tuid)
        db.users.update_one({"_id": tu["_id"]}, {"$unset": {"clinic_trial_used": "", "active_clinic_id": ""}})
        H = {"Authorization": f"Bearer {create_access_token(tuid, tu['email'], 'doctor', tu.get('token_version', 0))}"}
        st = requests.get(f"{URL}/v1/subscriptions/me", headers=H).json()["clinic_trial"]
        check("Essai : proposé sur la page Forfait (60 jours par défaut)", st == {"available": True, "days": 60}, st)
        r = requests.post(f"{URL}/clinic/trial", headers=H, json={"name": "TEST Clinique essai", "address": "Rue 2", "city": "Labé"})
        tc = db.clinic_tenants.find_one({"owner_user_id": tuid})
        made.append(tc["id"] if tc else "x")
        tm = db.clinic_members.find_one({"clinic_id": tc["id"], "user_id": tuid}) if tc else None
        me = requests.get(f"{URL}/clinic/me", headers=H).json()
        check("Essai : clinique créée, compte administrateur, mode Clinique ouvert", r.status_code == 200 and tc["billing"]["mode"] == "trial"
              and {"directeur", "administratrice"} <= set(tm["roles"]) and me.get("clinic_access") and r.json()["clinic_mode"], (r.text[:150], me))
        check("Essai : un seul par compte", requests.post(f"{URL}/clinic/trial", headers=H, json={"name": "TEST bis", "city": "Labé"}).status_code == 409
              and not requests.get(f"{URL}/v1/subscriptions/me", headers=H).json()["clinic_trial"]["available"])
        past = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()  # noqa: E731
        db.clinic_tenants.update_one({"id": tc["id"]}, {"$set": {"billing.trial_until": past(3)}})
        g = requests.get(f"{URL}/clinic/me", headers=H).json().get("billing", {})
        db.clinic_tenants.update_one({"id": tc["id"]}, {"$set": {"billing.trial_until": past(10)}})
        ro = requests.put(f"{URL}/clinic/options", headers=H, json={"timezone": "Africa/Conakry"})
        check("Fin d'essai : grâce puis lecture seule", g.get("state") == "grace" and ro.status_code == 403, (g, ro.status_code))
        LOOP.run_until_complete(activate(tuid, "CLINIQUE", 1, None))
        again = list(db.clinic_tenants.find({"owner_user_id": tuid}))
        check("Souscrire après l'essai reprend la même clinique", len(again) == 1 and again[0]["id"] == tc["id"] and again[0]["billing"]["mode"] == "subscription"
              and requests.put(f"{URL}/clinic/options", headers=H, json={"timezone": "Africa/Conakry"}).status_code == 200)
        # Admin : créer une clinique (essai, pilote, abonnement) avec invitation du directeur.
        if adm:
            r = adm.post(f"{URL}/admin/clinic-mode/clinics", json={"name": "TEST Admin essai", "city": "Conakry", "address": "Rue 3", "mode": "trial",
                                                                  "director_name": "TEST Directeur", "director_email": "test-directeur-admin@docsoins.com"})
            a1 = r.json().get("id")
            made.append(a1)
            inv = db.clinic_invites.find_one({"clinic_id": a1})
            check("Admin : clinique créée en essai, invitation directeur et administrateur, journal", r.status_code == 200
                  and db.clinic_tenants.find_one({"id": a1})["billing"]["mode"] == "trial" and inv and set(inv["roles"]) == {"directeur", "administratrice"}
                  and db.admin_audit_logs.find_one({"action_type": "CLINIC_CREATE", "target_id": a1}), r.text[:150])
            r2 = adm.post(f"{URL}/admin/clinic-mode/clinics", json={"name": "TEST Admin pilote", "city": "Conakry", "mode": "pilot", "pilot_until": "2027-06-30"})
            r3 = adm.post(f"{URL}/admin/clinic-mode/clinics", json={"name": "TEST Admin payant", "city": "Conakry", "mode": "subscription"})
            made += [r2.json().get("id"), r3.json().get("id")]
            b2 = db.clinic_tenants.find_one({"id": made[-2]})["billing"]
            check("Admin : pilote avec date de fin et abonnement payant enregistrés", b2["mode"] == "pilot" and b2["pilot_until"].startswith("2027-06-30")
                  and db.clinic_tenants.find_one({"id": made[-1]})["billing"]["mode"] == "subscription")
            # Activer un forfait à la main : la formule Clinique crée la clinique.
            d2 = db.users.find_one({"email": "test-medecin2@docsoins.test"})
            d2id = str(d2["_id"])
            extra_uids.append(d2id)
            body = {"doctor_user_id": d2id, "plan_name": "CLINIQUE", "months": 1, "amount_gnf": 0, "method": "CASH", "note": "TEST"}
            no = adm.post(f"{URL}/v1/admin/subscriptions/manual", json=body)
            ok = adm.post(f"{URL}/v1/admin/subscriptions/manual", json={**body, "clinic_name": "TEST Clinique manuelle", "clinic_city": "Kankan"})
            mc = db.clinic_tenants.find_one({"owner_user_id": d2id})
            made.append(mc["id"] if mc else "x")
            check("Forfait à la main Clinique : nom et ville demandés, clinique créée", no.status_code == 400 and ok.status_code == 200 and mc and mc["city"] == "Kankan", (no.text[:100], ok.text[:100]))
            if ok.status_code == 200:
                db.subscription_payments.delete_many({"reference": ok.json().get("reference")})
        db.users.update_one({"_id": tu["_id"]}, {"$unset": {"clinic_trial_used": "", "active_clinic_id": ""}})
    finally:
        db.users.update_one({"_id": u["_id"]}, {"$set": {"active_clinic_id": prev_active}} if prev_active else {"$unset": {"active_clinic_id": ""}})
        ids = [cid, *made]
        db.clinic_members.delete_many({"clinic_id": {"$in": ids}})
        db.clinic_invites.delete_many({"clinic_id": {"$in": ids}})
        db.clinic_catalog.delete_many({"clinic_id": {"$in": ids}})
        db.clinic_tenants.delete_many({"id": {"$in": ids}})
        db.subscriptions.delete_many({"user_id": {"$in": [owner, *extra_uids]}})
    print(f"\n{sum(R)}/{len(R)} vérifications réussies.")


if __name__ == "__main__":
    main()
