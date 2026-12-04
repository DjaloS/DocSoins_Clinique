"""Données fictives de l'espace patient (aperçu seulement) pour les captures : `python3 patient_seed.py` puis `python3 patient_seed.py clean`."""
import json
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = os.environ["SEED_USER_PASSWORD"].strip('"')
STATE = "/app/docs-source/patient_seed_state.json"
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
COLLS = ["appointments", "consultations", "prescriptions", "patient_documents", "deliveries", "invoices", "record_shares", "record_access_log",
         "notifications", "email_log", "medical_reports", "daily_cash_journals", "consent_log", "consultation_versions"]


def login(email):
    s = requests.Session()
    s.post(f"{API}/auth/login", json={"email": email, "password": PWD}).raise_for_status()
    return s


def seed():
    start = datetime.now(timezone.utc).isoformat()
    d = DB.doctors.find_one({})
    keep = {k: d.get(k) for k in ("is_demo", "schedule", "signature_png", "onmg_number")}
    DB.doctors.update_one({"id": d["id"]}, {"$set": {"is_demo": False, "schedule": {"days": {"0": [{"start": "08:00", "end": "12:00"}]}},
                                                     "signature_png": d.get("signature_png") or PNG, "onmg_number": d.get("onmg_number") or "ONMG-0000"}})
    pat, doc = login("patient@keneya.gn"), login("dr.diallo@keneya.gn")
    pid = pat.get(f"{API}/auth/me").json()["id"]
    free = list(DB.slots.find({"doctor_id": d["id"], "is_booked": False, "date": {"$gte": (date.today() + timedelta(days=2)).isoformat()}}).sort([("date", 1), ("start_time", 1)]).limit(2))
    booked = []
    for s in free:
        r = pat.post(f"{API}/appointments/book", json={"slot_id": s["id"], "mode": "IN_PERSON", "reason": "Consultation", "record_consent": True})
        r.raise_for_status()
        booked.append(r.json()["id"])
    DB.appointments.update_one({"id": booked[0]}, {"$set": {"record_consent": True}})
    first = booked[1]
    doc.patch(f"{API}/appointments/{first}/status", json={"status": "ARRIVED"}).raise_for_status()
    ref = uuid.uuid4().hex
    doc.post(f"{API}/prescriptions", json={"patient_id": pid, "patient_name": "Aboubacar Sylla", "appointment_id": first, "client_ref": ref, "items": [
        {"name": "Paracétamol 500 mg", "intakes": {"morning": 1, "noon": 1, "evening": 1}, "duration_days": 5, "quantity": 2, "unit": "boîte"},
        {"name": "Amoxicilline 500 mg", "intakes": {"morning": 1, "evening": 1}, "duration_days": 6, "quantity": 1, "unit": "boîte"}]}).raise_for_status()
    doc.post(f"{API}/consultations/finish", json={"client_ref": uuid.uuid4().hex, "patient_id": pid, "appointment_id": first, "rx_client_refs": [ref],
             "record": {"patient_id": pid, "allergies": [], "antecedents": "", "treatments": ""}, "motif": "Fièvre", "note": "Repos et hydratation.", "diagnosis": ""}).raise_for_status()
    json.dump({"start": start, "doctor": d["id"], "keep": keep, "slots": [s["id"] for s in free], "pid": pid}, open(STATE, "w"))
    print("seeded", booked)


def clean():
    st = json.load(open(STATE))
    q = {"$or": [{"created_at": {"$gte": st["start"]}}, {"at": {"$gte": st["start"]}}, {"sent_at": {"$gte": st["start"]}}, {"finished_at": {"$gte": st["start"]}}]}
    for c in COLLS:
        n = DB[c].delete_many(q).deleted_count
        if n:
            print(c, n)
    DB.slots.update_many({"id": {"$in": st["slots"]}}, {"$set": {"is_booked": False}})
    DB.doctors.update_one({"id": st["doctor"]}, {"$set": st["keep"]})
    DB.users.update_one({"_id": __import__("bson").ObjectId(st["pid"])}, {"$unset": {"notify_channels": ""}})
    os.remove(STATE)
    print("clean ok")


if __name__ == "__main__":
    clean() if sys.argv[1:] == ["clean"] else seed()
