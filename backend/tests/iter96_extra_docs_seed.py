# Iteration 96 : ajoute un compte rendu validé + un reçu + un envoi (portal) au patient démo, après docs-source/patient_seed.py.
# Les enregistrements créés sont nettoyés par `python3 patient_seed.py clean` (filtre created_at/sent_at >= start).
import json
import os
import uuid

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PWD = os.environ["SEED_USER_PASSWORD"].strip('"')

doc = requests.Session()
doc.post(f"{API}/auth/login", json={"email": "dr.diallo@keneya.gn", "password": PWD}).raise_for_status()
st = json.load(open("/app/docs-source/patient_seed_state.json"))
pid = st["pid"]
c = DB.consultations.find_one({"patient_id": pid})
appt = c["appointment_id"]
r = doc.post(f"{API}/reports/draft", json={"patient_id": pid, "kind": "compte_rendu", "use_ai": False, "motif": "Fièvre",
                                            "note": "Repos", "consult_ref": c.get("client_ref")})
print("draft", r.status_code, r.text[:200])
rid = r.json()["id"]
print("validate", doc.post(f"{API}/reports/{rid}/validate").status_code)
r = doc.post(f"{API}/billing/cash", json={"doctor_id": st["doctor"], "amount_gnf": 100000, "amount_received_gnf": 100000,
                                          "patient_name": "Aboubacar Sylla", "patient_id": pid, "appointment_id": appt,
                                          "method": "CASH", "client_ref": uuid.uuid4().hex})
print("cash", r.status_code, r.text[:200])
avail = doc.get(f"{API}/deliveries/appointment/{appt}").json()
print("avail", json.dumps(avail)[:600])
ids = [d["id"] for d in avail.get("documents", [])]
r = doc.post(f"{API}/deliveries/appointment/{appt}", json={"documents": ids, "channels": ["portal"]})
print("send", r.status_code, r.text[:300])
