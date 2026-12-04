# Iteration 82 seed (no admin token): completed consult w/ docs for TEST-doctor + COMPLETED appts with long names (secretary home 360px).
# `python tests/iter82_seed.py setup|cleanup`
import json
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend/tests")
import iter75_ui_seed as S  # noqa: E402

STATE = "/tmp/iter82_state.json"
LONG = "TEST_Mamadou Aliou Bangoura-Kouyaté Diallo Soumah"


def setup():
    S.TA.setup()
    users = {r: S.db.users.find_one({"email": S.TA.ACCOUNTS[r][0]}) for r in S.TA.ACCOUNTS}
    pid = str(users["patient"]["_id"])
    db = S.db
    st = {"appts": [], "rx": [], "reports": [], "consults": [],
          "journals_before": [j["date"] for j in db.daily_cash_journals.find({"doctor_id": S.DID}, {"date": 1})],
          "notif_before": [n["id"] for n in db.notifications.find({"user_id": pid}, {"id": 1})],
          "pdocs_before": [n["id"] for n in db.patient_documents.find({"patient_id": pid}, {"id": 1})],
          "doctor_phone": users["doctor"].get("phone"), "share": False}
    if not db.record_shares.find_one({"patient_id": pid, "doctor_id": S.DID, "active": True}):
        db.record_shares.insert_one({"patient_id": pid, "doctor_id": S.DID, "active": True, "basis": "share", "is_test": True, "created_at": datetime.now(timezone.utc).isoformat()})
        st["share"] = True
    doc = S.sess(users["doctor"])
    aid = S.appt(st, pid, "ARRIVED", "08:30", S.TA.ACCOUNTS["patient"][1])
    cref = uuid.uuid4().hex
    st["rx"].append(cref)
    print("rx", doc.post(f"{S.BASE}/api/prescriptions", json={"patient_id": pid, "patient_name": S.TA.ACCOUNTS["patient"][1], "items": [S.ITEM], "client_ref": cref, "appointment_id": aid}).status_code)
    r = doc.post(f"{S.BASE}/api/reports/draft", json={"patient_id": pid, "kind": "compte_rendu", "use_ai": False, "motif": "TEST82", "note": "TEST82", "rx_client_refs": [cref], "consult_ref": uuid.uuid4().hex}).json()
    st["reports"].append(r["id"])
    print("validate", doc.post(f"{S.BASE}/api/reports/{r['id']}/validate").status_code)
    f = doc.post(f"{S.BASE}/api/consultations/finish", json={"client_ref": uuid.uuid4().hex, "patient_id": pid, "appointment_id": aid, "record": {"patient_id": pid, "vitals": {}},
                                                             "motif": "TEST82", "note": "n", "diagnosis": "d", "rx_client_refs": [cref]})
    print("finish", f.status_code)
    st["consults"].append(f.json()["id"])
    print("cash", doc.post(f"{S.BASE}/api/billing/cash", json={"doctor_id": S.DID, "amount_gnf": 100000, "amount_received_gnf": 100000, "patient_name": S.TA.ACCOUNTS["patient"][1],
                                                             "patient_id": pid, "appointment_id": aid, "method": "CASH", "client_ref": str(uuid.uuid4())}).status_code)
    st["done"] = aid
    st["long"] = S.appt(st, pid, "COMPLETED", "10:30", LONG)
    today = datetime.now().astimezone()
    db.appointments.update_one({"id": st["long"]}, {"$set": {"completed_at": today.replace(hour=10, minute=58).astimezone(timezone.utc).isoformat(), "payment_status": "PAID"}})
    st["long2"] = S.appt(st, pid, "COMPLETED", "11:00", "TEST_Fatoumata Binta Camara-Sylla Touré")
    db.appointments.update_one({"id": st["long2"]}, {"$set": {"completed_at": datetime.now(timezone.utc).isoformat()}})
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st))


def cleanup():
    st = json.load(open(STATE))
    json.dump(st, open(S.STATE + ".82", "w"))
    orig = S.STATE
    S.STATE = STATE
    S.cleanup()
    S.STATE = orig


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
