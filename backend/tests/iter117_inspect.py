# Iteration 117: read-only inspection of records created since the snapshot (/tmp/iter117_before.json)
import os, sys, json
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
before = json.load(open("/tmp/iter117_before.json"))
for c in ("consultations", "invoices", "receipts", "prescriptions", "medical_reports", "appointments", "notifications", "consult_drafts", "consultation_versions", "prescription_events", "rx_share_links"):
    new = [d for d in db[c].find({}, {"_id": 0}) if (d.get("id") or "") not in before[c]]
    print(f"== {c}: {len(new)}")
    for d in new:
        if c == "consultations":
            print("  ", d["id"], d.get("patient_id"), d.get("status"), "followup=", d.get("followup"), "control=", d.get("control"))
        elif c == "appointments":
            print("  ", d["id"], d.get("date"), d.get("start_time"), d.get("status"), d.get("patient_id"), d.get("source") or d.get("kind"), d.get("slot_id"), d.get("fee_gnf"))
        elif c == "notifications":
            print("  ", d.get("id"), d.get("user_id"), (d.get("title") or "")[:60], (d.get("body") or d.get("message") or "")[:80])
        else:
            print("  ", d.get("id"), d.get("patient_id"), d.get("status"), d.get("amount_gnf"), d.get("created_at"))
booked = list(db.slots.find({"id": {"$in": sys.argv[1:]}}, {"_id": 0}))
print("slots newly booked:", booked)
