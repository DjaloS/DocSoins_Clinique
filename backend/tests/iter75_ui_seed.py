# Iteration 75 UI seed: completed consult (rx+report+receipt) for TEST-doctor, closed journal, 3 COMPLETED unpaid appts. `python tests/iter75_ui_seed.py setup|cleanup`
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from auth import create_access_token, create_refresh_token  # noqa: E402
import test_accounts as TA  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
STATE = "/tmp/iter75_state.json"
DID = "TEST-doctor"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
TOMORROW = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
ITEM = {"name": "TEST_Paracetamol 500 mg", "off_catalog": True, "unit": "comprimé",
        "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 5}


def tokens(u):
    v = u.get("token_version", 0)
    return {"access_token": create_access_token(str(u["_id"]), u["email"], u["role"], v), "refresh_token": create_refresh_token(str(u["_id"]), v)}


def sess(u):
    s = requests.Session()
    s.cookies.set("access_token", tokens(u)["access_token"])
    return s


def appt(st, pid, status, t, name):
    aid = f"TEST_iter75ui_{uuid.uuid4().hex[:6]}"
    db.appointments.insert_one({"id": aid, "doctor_id": DID, "doctor_name": "Dr TEST-Medecin Bah", "patient_id": pid, "patient_name": name,
                                "date": TODAY, "start_time": t, "end_time": None, "mode": "IN_PERSON", "reason": "TEST", "status": status,
                                "fee_gnf": 100000, "payment_status": "PENDING", "booked_by": "secretary", "created_at": datetime.now(timezone.utc).isoformat()})
    st["appts"].append(aid)
    return aid


def setup():
    TA.setup()
    users = {r: db.users.find_one({"email": TA.ACCOUNTS[r][0]}) for r in TA.ACCOUNTS}
    users["admin"] = db.users.find_one({"role": "admin"})
    pid = str(users["patient"]["_id"])
    st = {"appts": [], "rx": [], "reports": [], "consults": [], "journals_before": [j["date"] for j in db.daily_cash_journals.find({"doctor_id": DID}, {"date": 1})],
          "notif_before": [n["id"] for n in db.notifications.find({"user_id": pid}, {"id": 1})],
          "pdocs_before": [n["id"] for n in db.patient_documents.find({"patient_id": pid}, {"id": 1})],
          "doctor_phone": users["doctor"].get("phone"), "share": False}
    if not db.record_shares.find_one({"patient_id": pid, "doctor_id": DID, "active": True}):
        db.record_shares.insert_one({"patient_id": pid, "doctor_id": DID, "active": True, "basis": "share", "is_test": True, "created_at": datetime.now(timezone.utc).isoformat()})
        st["share"] = True
    db.users.update_one({"_id": users["doctor"]["_id"]}, {"$set": {"phone": "+224620123456"}})
    doc = sess(users["doctor"])
    # completed consult with documents
    aid = appt(st, pid, "ARRIVED", "08:30", TA.ACCOUNTS["patient"][1])
    cref = uuid.uuid4().hex
    st["rx"].append(cref)
    print("rx", doc.post(f"{BASE}/api/prescriptions", json={"patient_id": pid, "patient_name": TA.ACCOUNTS["patient"][1], "items": [ITEM], "client_ref": cref, "appointment_id": aid}).status_code)
    r = doc.post(f"{BASE}/api/reports/draft", json={"patient_id": pid, "kind": "compte_rendu", "use_ai": False, "motif": "TEST75UI", "note": "TEST75UI", "rx_client_refs": [cref], "consult_ref": uuid.uuid4().hex}).json()
    st["reports"].append(r["id"])
    print("validate", doc.post(f"{BASE}/api/reports/{r['id']}/validate").status_code)
    f = doc.post(f"{BASE}/api/consultations/finish", json={"client_ref": uuid.uuid4().hex, "patient_id": pid, "appointment_id": aid, "record": {"patient_id": pid, "vitals": {}},
                                                         "motif": "TEST75UI", "note": "n", "diagnosis": "d", "rx_client_refs": [cref]})
    print("finish", f.status_code)
    st["consults"].append(f.json()["id"])
    print("cash", doc.post(f"{BASE}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": 100000, "amount_received_gnf": 100000, "patient_name": TA.ACCOUNTS["patient"][1],
                                                         "patient_id": pid, "appointment_id": aid, "method": "CASH", "client_ref": str(uuid.uuid4())}).status_code)
    st["done"] = aid
    # journal closed + unpaid completed appts for late / offline
    j = db.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY})
    if j and j["status"] != "CLOSED":
        print("close", doc.post(f"{BASE}/api/billing/journal/close", json={"doctor_id": DID}).status_code)
    st["late"] = appt(st, pid, "COMPLETED", "10:00", "TEST_Late Patient")
    st["offline"] = appt(st, pid, "COMPLETED", "10:30", "TEST_Offline Patient")
    db.appointments.update_one({"id": st["late"]}, {"$set": {"completed_at": datetime.now(timezone.utc).isoformat()}})
    db.appointments.update_one({"id": st["offline"]}, {"$set": {"completed_at": datetime.now(timezone.utc).isoformat()}})
    st["tokens"] = {r: tokens(u) for r, u in users.items()}
    json.dump(st, open(STATE, "w"))
    print(json.dumps({k: v for k, v in st.items() if k != "tokens"}))


def cleanup():
    st = json.load(open(STATE))
    pid = str(db.users.find_one({"email": TA.ACCOUNTS["patient"][0]})["_id"])
    ids = st["appts"]
    print("appts", db.appointments.delete_many({"id": {"$in": ids}}).deleted_count)
    inv = [i["id"] for i in db.invoices.find({"appointment_id": {"$in": ids}}, {"id": 1})]
    print("invoices", db.invoices.delete_many({"id": {"$in": inv}}).deleted_count)
    print("receipts", db.receipts.delete_many({"invoice_id": {"$in": inv}}).deleted_count)
    db.consultations.delete_many({"id": {"$in": st["consults"]}})
    db.consultation_versions.delete_many({"consultation_id": {"$in": st["consults"]}})
    db.prescriptions.delete_many({"client_ref": {"$in": st["rx"]}})
    db.medical_reports.delete_many({"id": {"$in": st["reports"]}})
    print("deliveries", db.deliveries.delete_many({"appointment_id": {"$in": ids}}).deleted_count)
    db.notifications.delete_many({"user_id": pid, "id": {"$nin": st["notif_before"]}, "kind": "document"})
    db.patient_documents.delete_many({"patient_id": pid, "id": {"$nin": st["pdocs_before"]}})
    for d in (TODAY, TOMORROW):
        if d not in st["journals_before"]:
            print("journal", d, db.daily_cash_journals.delete_many({"doctor_id": DID, "date": d}).deleted_count)
    u = {"$set": {"phone": st["doctor_phone"]}} if st["doctor_phone"] else {"$unset": {"phone": ""}}
    db.users.update_one({"email": TA.ACCOUNTS["doctor"][0]}, u)
    if st["share"]:
        db.record_shares.delete_many({"patient_id": pid, "doctor_id": DID, "is_test": True})


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
