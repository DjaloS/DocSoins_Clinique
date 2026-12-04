# Iteration 118 snapshot/restore of demo doctor profile fields, templates (name, uses), signature. --save | --restore | (show)
import os, sys, json
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
F = "/tmp/iter118_before.json"
KEYS = ["name", "specialty", "secondary_specialties", "address", "city", "district", "phone", "languages", "bio", "consultation_fee_gnf", "refund_deadline_hours", "onmg_number"]
u = db.users.find_one({"email": "dr.diallo@keneya.gn"}); uid = str(u["_id"])
prof = db.doctors.find_one({"user_id": uid})
tpls = list(db.rx_templates.find({"doctor_id": uid}, {"_id": 0, "id": 1, "name": 1, "uses": 1, "is_demo_data": 1}))
cur = {"profile": {k: prof.get(k) for k in KEYS}, "templates": tpls, "has_sig_doc": "signature_png" in prof, "has_sig_user": "signature_png" in u,
       "drafts": db.consult_drafts.count_documents({"doctor_user_id": uid})}
if "--save" in sys.argv:
    json.dump(cur, open(F, "w"), default=str, ensure_ascii=False, indent=1); print("saved")
elif "--restore" in sys.argv:
    b = json.load(open(F))
    db.doctors.update_one({"_id": prof["_id"]}, {"$set": b["profile"]})
    for t in b["templates"]:
        st = {"name": t["name"]}
        if t.get("uses") is None:
            db.rx_templates.update_one({"id": t["id"]}, {"$set": st, "$unset": {"uses": ""}})
        else:
            st["uses"] = t["uses"]; db.rx_templates.update_one({"id": t["id"]}, {"$set": st})
    if not b["has_sig_doc"]:
        db.doctors.update_one({"_id": prof["_id"]}, {"$unset": {"signature_png": "", "signature_updated_at": ""}})
    if not b["has_sig_user"]:
        db.users.update_one({"_id": u["_id"]}, {"$unset": {"signature_png": ""}})
    print("restored")
print(json.dumps(cur, default=str, ensure_ascii=False, indent=1))
