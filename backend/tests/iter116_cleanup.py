# Cleanup (iteration 116): removes ONLY explicit ids created by the iter116 UI run (Aissatou x2) + iter115 orphan slot + Mamadou test consult (08:10, non-demo)
# Also removes demo doctor signature and resets demo appointments of the day. Run with --apply.
import os, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from routers.records import dec_fields, enc_fields
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = "--apply" in sys.argv
PID, MAM = "6afc652d5dcba12b580d19f4", "6afc652e5dcba12b580d19f6"
APPTS = ["7b4eec5d-d56c-4b47-817a-df2ee00656f5", "d4383a43-1d11-4613-8f0c-45a3acc94c8c", "071b70f5-f037-4fc0-8d0f-c8aa9934df47"]
CONS = ["da1caa71-9cfc-415d-8c0f-b8a3bc978a11", "e9410bc1-e23e-454f-b0d4-e438daaecfe2", "e7745ff4-2b17-435b-99a6-883c9053f67a"]
REFS = ["f1d953b0-4b65-4f37-8800-2ad0a30dae6f", "0317bfe1-5cb6-4e85-80f2-bd6cc71b949c", "f5723669-43e2-4794-81c7-fadb77e4c999"]
INV, RX, REPS = "e523cec9-4f6b-4b0e-a7d4-e230e05e251d", "a860910b-1557-438f-8b32-080f75275d5b", ["3936399d-6fde-400d-b46f-86ee32b5da8d", "032aeecf-6b22-41ce-9759-8aa545dd22bb"]
SLOTS = ["d3248990-8242-4a8c-a0c1-4db3d4939d15", "80fb03fb-e3ac-43e3-93a4-a6641cb3cf6b"]
SINCE = "2026-11-19T08:34"
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"}); uid = str(doc["_id"])
prof = db.doctors.find_one({"user_id": uid}); did = prof["id"]
q = {"consultations": {"id": {"$in": CONS}, "is_demo_data": {"$ne": True}}, "appointments": {"id": {"$in": APPTS}, "is_demo_data": {"$ne": True}},
     "slots": {"id": {"$in": SLOTS}}, "prescriptions": {"id": RX}, "prescription_events": {"prescription_id": RX}, "rx_share_links": {"prescription_id": RX},
     "medical_reports": {"id": {"$in": REPS}}, "receipts": {"invoice_id": INV}, "consultation_versions": {"consultation_id": {"$in": CONS}},
     "record_history": {"patient_id": PID, "by": uid, "at": {"$gte": SINCE}}, "notifications": {"user_id": PID, "created_at": {"$gte": SINCE}},
     "consult_drafts": {"doctor_user_id": uid}}
for coll, f in q.items():
    n = db[coll].count_documents(f); print(coll, n)
    if APPLY and n: db[coll].delete_many(f)
inv = db.invoices.find_one({"id": INV, "is_demo_data": {"$ne": True}})
if inv and APPLY:
    db.daily_cash_journals.update_one({"doctor_id": did, "date": inv["date"]}, {"$inc": {"total_cash": -inv["amount_gnf"], "count": -1}})
    db.invoices.delete_one({"id": INV})
rec = db.patient_records.find_one({"patient_id": PID})
f = dec_fields(rec["fields"]); print("vitals now", f.get("vitals"))
if APPLY:
    f["vitals"] = {**(f.get("vitals") or {}), "temperature": "38,6"}
    db.patient_records.update_one({"_id": rec["_id"]}, {"$set": {"fields": enc_fields(f)}, "$pull": {"clinical_notes": {"client_ref": {"$in": REFS}}, "vitals_history": {"date": {"$gte": SINCE}}}})
    db.patient_records.update_one({"patient_id": MAM}, {"$pull": {"clinical_notes": {"client_ref": REFS[2]}}})
    db.doctors.update_one({"_id": prof["_id"]}, {"$unset": {"signature_png": "", "signature_updated_at": ""}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": {"signature_png": ""}})
    db.appointments.update_many({"id": {"$in": ["DEMO_L2_9bd6630975904d8eb50ef84e797bac57", "DEMO_L2_d433082b53f445daade2470a6e6281d5"]}}, {"$set": {"status": "ARRIVED", "payment_status": "UNPAID"}, "$unset": {"paid_gnf": ""}})
    db.appointments.update_many({"id": {"$in": ["DEMO_L2_a1d5152c12394075a78fd1f0ef101835", "DEMO_L2_32589cde452f4965b08ca5f0cceae3ea"]}}, {"$set": {"status": "CONFIRMED"}})
print("doctor sig", bool(prof.get("signature_png")))
