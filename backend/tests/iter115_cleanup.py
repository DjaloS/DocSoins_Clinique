# Cleanup (iteration 115): removes ONLY the data created by the iter115 UI run on Aissatou (explicit ids) + demo doctor signature
import os, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from routers.records import dec_fields, enc_fields
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = "--apply" in sys.argv
PID = "6afc652d5dcba12b580d19f4"
CONS, REF, APPT, INV = "aaf06638-675d-4498-8256-bd43035d9bd9", "b4b5d27e-3af9-47f5-a9f1-e1c5303df359", "039654b5-9b99-46dd-970e-0ea66ba1b5af", "043233a3-ca8a-40e5-93d0-fb4891488e7d"
RX, REP, SINCE = "6bfd5588-6e36-41b8-8dd8-153db028718f", "abd3527c-1828-4dba-96b9-d9e5235016da", "2026-11-19T08:18"
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"}); uid = str(doc["_id"])
prof = db.doctors.find_one({"user_id": uid}); did = prof["id"]
fu = list(db.appointments.find({"patient_id": PID, "doctor_id": did, "date": "2026-11-26", "is_demo_data": {"$ne": True}}, {"id": 1, "start_time": 1, "created_at": 1}))
print("followup appts", fu)
q = {"consultations": {"id": CONS, "is_demo_data": {"$ne": True}}, "appointments": {"id": {"$in": [APPT] + [a["id"] for a in fu]}, "is_demo_data": {"$ne": True}},
     "prescriptions": {"id": RX}, "prescription_events": {"prescription_id": RX}, "rx_share_links": {"prescription_id": RX},
     "medical_reports": {"id": REP}, "receipts": {"invoice_id": INV}, "consultation_versions": {"consultation_id": CONS},
     "record_history": {"patient_id": PID, "by": uid, "at": {"$gte": SINCE}}, "notifications": {"user_id": PID, "created_at": {"$gte": SINCE}},
     "consult_drafts": {"doctor_user_id": uid, "patient_id": PID}}
for coll, f in q.items():
    if coll in db.list_collection_names():
        n = db[coll].count_documents(f); print(coll, n)
        if APPLY and n: db[coll].delete_many(f)
inv = db.invoices.find_one({"id": INV, "is_demo_data": {"$ne": True}})
if inv:
    print("invoice", inv["amount_gnf"], inv["date"])
    if APPLY:
        db.daily_cash_journals.update_one({"doctor_id": did, "date": inv["date"]}, {"$inc": {"total_cash": -inv["amount_gnf"], "count": -1}})
        db.invoices.delete_one({"id": INV})
rec = db.patient_records.find_one({"patient_id": PID})
f = dec_fields(rec["fields"]); print("vitals now", f.get("vitals"))
if APPLY:
    f["vitals"] = {**(f.get("vitals") or {}), "temperature": "38,6"}
    db.patient_records.update_one({"_id": rec["_id"]}, {"$set": {"fields": enc_fields(f)}, "$pull": {"clinical_notes": {"client_ref": REF}, "vitals_history": {"date": {"$gte": SINCE}}}})
    db.doctors.update_one({"_id": prof["_id"]}, {"$unset": {"signature_png": "", "signature_updated_at": ""}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": {"signature_png": ""}})
print("doctor sig", bool(prof.get("signature_png")))
