# Iteration 73 : RDV de test du jour pour TEST-doctor (accueil secrétaire). `python tests/iter73_seed.py setup|cleanup`
import json
import os
import sys
import uuid
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
STATE = "/tmp/iter73_state.json"
DOC = "TEST-doctor"


def token(role):
    import subprocess
    return subprocess.check_output([sys.executable, "tests/test_accounts.py", "token", role], cwd="/app/backend").decode().strip()


def setup():
    today = datetime.now(timezone.utc).date().isoformat()
    p = db.users.find_one({"email": "test-patient@docsoins.test"})
    d = db.doctors.find_one({"id": DOC})
    st = {"appts": [], "invoices": [], "journal_existed": bool(db.daily_cash_journals.find_one({"doctor_id": DOC, "date": today})) if "daily_cash_journals" in db.list_collection_names() else None, "today": today, "started": datetime.now(timezone.utc).isoformat()}
    specs = [("ARR", "ARRIVED", "09:30", True), ("DONE", "COMPLETED", "10:00", False), ("PAID", "COMPLETED", "10:30", False)]
    for tag, status, t, walk in specs:
        aid = f"TEST_iter73_{tag}_{uuid.uuid4().hex[:6]}"
        a = {"id": aid, "slot_id": None, "doctor_id": DOC, "doctor_name": d["name"], "patient_id": str(p["_id"]),
             "patient_name": f"TEST_{tag} Patient", "patient_phone": None, "date": today, "start_time": t, "end_time": None,
             "mode": "IN_PERSON", "reason": "TEST", "status": status, "online_payment_required": False,
             "fee_gnf": 120000, "payment_status": "PENDING", "invoice_id": None, "booked_by": "secretary",
             "created_at": datetime.now(timezone.utc).isoformat()}
        if walk:
            a["walk_in"] = True
            a["arrived_at"] = datetime.now(timezone.utc).isoformat()
        db.appointments.insert_one(dict(a))
        st["appts"].append({"tag": tag, "id": aid})
    paid = next(x["id"] for x in st["appts"] if x["tag"] == "PAID")
    r = requests.post(f"{BASE}/api/billing/cash", headers={"Authorization": f"Bearer {token('secretary')}"},
                      json={"doctor_id": DOC, "amount_gnf": 120000, "amount_received_gnf": 120000, "patient_name": "TEST_PAID Patient",
                            "patient_id": str(p["_id"]), "appointment_id": paid, "method": "CASH", "client_ref": str(uuid.uuid4())})
    print("cash", r.status_code, r.text[:200])
    if r.ok:
        st["invoices"].append(r.json()["id"])
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st))


def cleanup():
    st = json.load(open(STATE))
    ids = [a["id"] for a in st["appts"]]
    print("appts", db.appointments.delete_many({"id": {"$in": ids}}).deleted_count)
    inv = list(db.invoices.find({"appointment_id": {"$in": ids}}, {"id": 1}))
    inv_ids = list({*st["invoices"], *[i["id"] for i in inv]})
    print("invoices", db.invoices.delete_many({"id": {"$in": inv_ids}}).deleted_count)
    for c in db.list_collection_names():
        if "receipt" in c:
            print(c, db[c].delete_many({"invoice_id": {"$in": inv_ids}}).deleted_count)
    print("messages", db.messages.delete_many({"id": {"$in": st.get("messages", [])}}).deleted_count)
    if st.get("journal_existed") is False:
        print("journal", db.daily_cash_journals.delete_many({"doctor_id": DOC, "date": st["today"]}).deleted_count)
    print("state", st)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
