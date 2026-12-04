# UI seed for iteration 66 (permanent TEST- accounts): `python tests/iter66_ui_seed.py setup|appt|cleanup`
# setup: care share TEST-doctor<->TEST-Patient + ARRIVED appointment today + tokens in /tmp/iter66.json. cleanup: only data created on TEST-Patient.
import json
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend/tests")
import test_accounts as TA  # noqa: E402

db = TA.db
F = "/tmp/iter66.json"


def appt(status="ARRIVED", time="09:00"):
    acc = json.load(open("/tmp/test_accounts.json"))
    aid = f"test66-appt-{uuid.uuid4().hex[:8]}"
    db.appointments.insert_one({"id": aid, "doctor_id": "TEST-doctor", "patient_id": acc["patient"]["uid"], "patient_name": TA.ACCOUNTS["patient"][1],
                                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "start_time": time, "end_time": "09:15", "is_test": True,
                                "status": status, "fee_gnf": 100000, "created_at": datetime.now(timezone.utc).isoformat()})
    return aid


if __name__ == "__main__":
    cmd = sys.argv[1]
    acc = TA.setup()
    pid = acc["patient"]["uid"]
    if cmd == "setup":
        db.record_shares.update_one({"patient_id": pid, "doctor_id": "TEST-doctor"}, {"$set": {"active": True, "basis": "share", "is_test": True}}, upsert=True)
        out = {"pid": pid, "pname": TA.ACCOUNTS["patient"][1], "aid": appt()}
        u = db.users.find_one({"email": TA.ACCOUNTS["doctor"][0]})
        out["tok"] = TA.create_access_token(str(u["_id"]), u["email"], "doctor", u.get("token_version", 0))
        json.dump(out, open(F, "w")); print(json.dumps(out)[:200])
    elif cmd == "appt":
        print(appt(*sys.argv[2:]))
    elif cmd == "cleanup":
        uid = acc["doctor"]["uid"]
        aids = [a["id"] for a in db.appointments.find({"patient_id": pid, "doctor_id": "TEST-doctor"}, {"id": 1})]
        cids = [c["id"] for c in db.consultations.find({"patient_id": pid, "doctor_user_id": uid}, {"id": 1})]
        print("appts", db.appointments.delete_many({"id": {"$in": aids}}).deleted_count,
              "inv", db.invoices.delete_many({"appointment_id": {"$in": aids}}).deleted_count,
              "consults", db.consultations.delete_many({"id": {"$in": cids}}).deleted_count,
              "versions", db.consultation_versions.delete_many({"consultation_id": {"$in": cids}}).deleted_count,
              "rx", db.prescriptions.delete_many({"patient_id": pid, "doctor_id": uid}).deleted_count,
              "reports", db.medical_reports.delete_many({"patient_id": pid, "doctor_user_id": uid}).deleted_count,
              "records", db.patient_records.delete_many({"patient_id": pid}).deleted_count,
              "journals", db.daily_cash_journals.delete_many({"doctor_id": "TEST-doctor"}).deleted_count,
              "shares", db.record_shares.delete_many({"patient_id": pid, "doctor_id": "TEST-doctor"}).deleted_count)
