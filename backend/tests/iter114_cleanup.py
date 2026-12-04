# Cleanup (iteration 114): removes ONLY the non-demo consultations finished today by the demo doctor (iter113/114 tests) and linked docs
import os, sys
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = "--apply" in sys.argv
today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"}); uid = str(doc["_id"])
did = db.doctors.find_one({"user_id": uid})["id"]
CONS = ["6d1b803c-c145-48dc-9d04-3e1789a6c0c7", "8a76a2e4-3723-47d5-ad9b-73260e1b1cfd", "ca74ae01-1f6c-40a5-b449-f057e2b1e3ba", "0073eed5-af3b-4195-89a1-357e1e8ffd20"]
INVS = ["51587bd7-d9e6-4901-9776-b47b5f382586", "16ead8cb-ed15-4949-927a-43650bf235b5", "11fa1445-0ff7-42e7-9f42-d9fa03b28d59"]
cons = list(db.consultations.find({"id": {"$in": CONS}, "is_demo_data": {"$ne": True}}))
refs = [c["client_ref"] for c in cons]
rx_refs = [r for c in cons for r in (c.get("rx_client_refs") or [])]
codes = [p.get("code") for c in cons for p in (c.get("prescriptions") or [])]
rxs = list(db.prescriptions.find({"$or": [{"client_ref": {"$in": rx_refs or ["-"]}}, {"code": {"$in": codes or ["-"]}}], "is_demo_data": {"$ne": True}}, {"id": 1, "code": 1}))
rx_ids = [r["id"] for r in rxs]
print("consultations", len(cons), "rx", [r["code"] for r in rxs])
q = {
    "prescriptions": {"id": {"$in": rx_ids or ["-"]}},
    "prescription_events": {"prescription_id": {"$in": rx_ids or ["-"]}},
    "rx_share_links": {"prescription_id": {"$in": rx_ids or ["-"]}},
    "medical_reports": {"consult_ref": {"$in": refs or ["-"]}, "is_demo_data": {"$ne": True}},
    "consultation_versions": {"consult_id": {"$in": CONS}},
    "receipts": {"invoice_id": {"$in": INVS}},
}
for coll, f in q.items():
    if coll in db.list_collection_names():
        n = db[coll].count_documents(f); print(coll, n)
        if APPLY and n: db[coll].delete_many(f)
invs = list(db.invoices.find({"id": {"$in": INVS}, "is_demo_data": {"$ne": True}}))
for i in invs:
    print("invoice", i["id"], i["method"], i["amount_gnf"], i["date"])
    if APPLY:
        field = {"CASH": "total_cash", "ORANGE_MONEY": "total_orange_money", "MTN_MOMO": "total_mtn_momo", "CARD": "total_card"}[i["method"]]
        db.daily_cash_journals.update_one({"doctor_id": did, "date": i["date"], "status": "OPEN"}, {"$inc": {field: -i["amount_gnf"], "count": -1}})
        db.invoices.delete_one({"id": i["id"]})
# clinical notes pushed by these consultations
for c in cons:
    r = db.patient_records.find_one({"patient_id": c["patient_id"], "clinical_notes.client_ref": c["client_ref"]}, {"_id": 1})
    print("note for", c["patient_id"], bool(r))
    if APPLY and r: db.patient_records.update_one({"_id": r["_id"]}, {"$pull": {"clinical_notes": {"client_ref": c["client_ref"]}}})
# record_history entries written today by the doctor at/after 03:30 UTC (tests) for demo patients
pids = list({c["patient_id"] for c in cons} | {"6afc652d5dcba12b580d19f4"})
rh = {"patient_id": {"$in": pids}, "by": uid, "at": {"$gte": f"{today}T03:30"}}
print("record_history", db.record_history.count_documents(rh), [ (h.get("field") or h.get("kind"), h["at"]) for h in db.record_history.find(rh)])
if APPLY: db.record_history.delete_many(rh)
nt = {"user_id": {"$in": pids}, "created_at": {"$gte": f"{today}T03:30"}}
if "notifications" in db.list_collection_names():
    print("notifications", db.notifications.count_documents(nt))
    if APPLY: db.notifications.delete_many(nt)
dr = {"doctor_user_id": uid, "patient_id": "6afc652d5dcba12b580d19f4"}
print("drafts aissatou", db.consult_drafts.count_documents(dr))
if APPLY:
    db.consult_drafts.delete_many(dr)
    db.consultations.delete_many({"id": {"$in": CONS}, "is_demo_data": {"$ne": True}})
    unset = {"invoice_id": "", "completed_at": "", "paid_gnf": ""}
    db.appointments.update_one({"id": "DEMO_L2_d433082b53f445daade2470a6e6281d5"}, {"$set": {"status": "ARRIVED", "payment_status": "UNPAID"}, "$unset": unset})
    db.appointments.update_one({"id": "DEMO_L2_a1d5152c12394075a78fd1f0ef101835"}, {"$set": {"status": "CONFIRMED", "payment_status": "UNPAID"}, "$unset": unset})
    db.appointments.update_one({"id": "DEMO_L2_9bd6630975904d8eb50ef84e797bac57"}, {"$set": {"status": "ARRIVED"}, "$unset": {"completed_at": ""}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": {"signature_png": "", "signature_updated_at": ""}})
    db.doctors.update_one({"user_id": uid}, {"$unset": {"signature_png": "", "signature_updated_at": ""}})
    print("APPLIED")
