# Cleanup (iteration 117): removes ONLY explicit ids created by the iter117 UI run, frees the booked control slot,
# restores demo patient record fields from /tmp/iter117_before.json, removes the demo doctor signature, resets demo appointments. Run with --apply.
import os, sys, json
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from routers.records import enc_fields
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = "--apply" in sys.argv
AIS, MAM = "6afc652d5dcba12b580d19f4", "6afc652e5dcba12b580d19f6"
CONS = ["2f2cd2e9-d1eb-49ca-b60b-323f38c7e175", "d7379f53-cf54-4483-bbee-7363edb829b0"]
INVS = ["a3069e0a-3473-41e1-8341-9119acb5ebeb", "f61dd7df-8bee-4378-beed-7a140937906d"]
RECS = ["fb80a6ed-3e44-4db3-b3e9-0786e5b126cd", "385bdd37-e459-4654-b1e2-00b0aa46d502"]
RX, REPS = "e7dd1b58-8fa0-4a72-8a2f-86448f2d1a78", ["25772c9d-fedd-4564-98c9-6edb8634ea35", "d6e45b48-1e35-493d-b958-44405c328cd8"]
APPTS = ["72636e7a-5eee-4d7f-9633-be2d0c86390c", "08e0195c-0b07-426b-a805-5d9117201956"]
NOTIFS = ["97a92dda-8125-4472-b114-82bee7c5c922", "f9528ce3-4b23-4398-9d4a-61a910b1b292", "355cfe20-1360-44df-9f68-949d77de40dc", "ed51eb97-dac3-4dd7-b2bf-de1edc02a304",
          "37011ace-a3b8-4d42-9413-c67c8e3279f5", "896b55f9-3736-47ae-b257-f2281e0aa159", "e933d0f6-f959-4b8a-ac6d-d3c4e220fb08", "e5efa271-e28f-46da-a72f-975c54374295",
          "bf709bca-1c72-4e8f-b92a-f7a5717c9ba0"]
SLOT, SINCE = "5d813e86-d127-4e6b-b5c8-97d3383e24cd", "2026-11-19T09:28"
before = json.load(open("/tmp/iter117_before.json"))
doc = db.users.find_one({"email": "dr.diallo@keneya.gn"}); uid = str(doc["_id"])
prof = db.doctors.find_one({"user_id": uid}); did = prof["id"]
refs = [c.get("client_ref") for c in db.consultations.find({"id": {"$in": CONS}}, {"client_ref": 1})]
q = {"consultations": {"id": {"$in": CONS}, "is_demo_data": {"$ne": True}}, "appointments": {"id": {"$in": APPTS}, "is_demo_data": {"$ne": True}},
     "prescriptions": {"id": RX}, "prescription_events": {"prescription_id": RX}, "rx_share_links": {"prescription_id": RX},
     "medical_reports": {"id": {"$in": REPS}}, "receipts": {"id": {"$in": RECS}}, "consultation_versions": {"consultation_id": {"$in": CONS}},
     "record_history": {"patient_id": {"$in": [AIS, MAM]}, "by": uid, "at": {"$gte": SINCE}}, "notifications": {"id": {"$in": NOTIFS}},
     "consult_drafts": {"doctor_user_id": uid}}
for coll, f in q.items():
    n = db[coll].count_documents(f); print(coll, n)
    if APPLY and n: db[coll].delete_many(f)
for inv in db.invoices.find({"id": {"$in": INVS}, "is_demo_data": {"$ne": True}}):
    print("invoice", inv["id"], inv["amount_gnf"])
    if APPLY:
        db.daily_cash_journals.update_one({"doctor_id": did, "date": inv["date"]}, {"$inc": {"total_cash": -inv["amount_gnf"], "count": -1}})
        db.invoices.delete_one({"id": inv["id"]})
if APPLY:
    db.slots.update_one({"id": SLOT}, {"$set": {"is_booked": False}})
    for pid in (AIS, MAM):
        snap = before["records"][pid]
        db.patient_records.update_one({"patient_id": pid}, {"$set": {"fields": enc_fields(snap["fields"])},
                                       "$pull": {"clinical_notes": {"client_ref": {"$in": refs}}, "vitals_history": {"date": {"$gte": SINCE}}}})
    db.doctors.update_one({"_id": prof["_id"]}, {"$unset": {"signature_png": "", "signature_updated_at": ""}})
    db.users.update_one({"_id": doc["_id"]}, {"$unset": {"signature_png": ""}})
    db.appointments.update_many({"id": {"$in": ["DEMO_L2_9bd6630975904d8eb50ef84e797bac57", "DEMO_L2_d433082b53f445daade2470a6e6281d5"]}}, {"$set": {"status": "ARRIVED", "payment_status": "UNPAID"}, "$unset": {"paid_gnf": ""}})
    db.appointments.update_many({"id": {"$in": ["DEMO_L2_a1d5152c12394075a78fd1f0ef101835", "DEMO_L2_32589cde452f4965b08ca5f0cceae3ea"]}}, {"$set": {"status": "CONFIRMED"}})
print("refs", refs)
