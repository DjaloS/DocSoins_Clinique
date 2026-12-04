# Iteration 117: snapshot (read-only) of ids existing before the test run + demo patient record fields, saved to /tmp/iter117_before.json
import os, sys, json
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from routers.records import dec_fields
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
out = {}
for c in ("consultations", "invoices", "receipts", "prescriptions", "medical_reports", "appointments", "slots", "notifications", "consult_drafts", "consultation_versions", "prescription_events", "rx_share_links"):
    out[c] = [d.get("id") or str(d["_id"]) for d in db[c].find({}, {"id": 1})]
recs = {}
for pid in ("6afc652d5dcba12b580d19f4", "6afc652e5dcba12b580d19f6"):
    r = db.patient_records.find_one({"patient_id": pid})
    f = dec_fields(r["fields"]) if r else {}
    recs[pid] = {"fields": f, "notes": len(r.get("clinical_notes", [])) if r else 0, "vh": len(r.get("vitals_history", [])) if r else 0}
    print(pid, {k: f.get(k) for k in ("allergies", "no_known_allergy", "vitals", "antecedents", "treatments")}, recs[pid]["notes"], recs[pid]["vh"])
out["records"] = recs
out["slots_state"] = {s["id"]: s.get("status") or s.get("booked") for s in db.slots.find({}, {"id": 1, "status": 1, "booked": 1})}
if "--save" in sys.argv:
    json.dump(out, open("/tmp/iter117_before.json", "w"), default=str)
    print("saved", {k: len(v) for k, v in out.items() if isinstance(v, list)})
u = db.users.find_one({"_id": __import__("bson").ObjectId("6afc652e5dcba12b580d19f6")}, {"email": 1})
print("mamadou", u)
