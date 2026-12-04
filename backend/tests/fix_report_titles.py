import os, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
from security import encrypt_json, decrypt_json
import report_ai

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
known = {t for v in report_ai.SECTIONS.values() for t in v} | {t for d in report_ai.SPECIALTY_EXTRA.values() for v in d.values() for t in v}


def fix(secs, expected):
    out, changed = [], 0
    for i, s in enumerate(secs):
        t, c = s.get("title") or "", s.get("content") or ""
        if t not in known and i < len(expected):
            changed += 1
            c = c if t.strip() in c else (f"{t.strip()}\n{c}" if c.strip() else t.strip())
            t = expected[i]
        out.append({"title": t, "content": c})
    return out, changed


reports = sections = 0
for doc in db.medical_reports.find({}):
    doctor = db.doctors.find_one({"user_id": doc["doctor_user_id"]}) or {}
    tpl = (doctor.get("report_templates") or {}).get(doc["kind"]) or {}
    expected = report_ai.sections_for(doc["kind"], doctor.get("specialty"), tpl)
    known_local = known | set(expected)
    secs, n = fix([s for s in decrypt_json(doc.get("enc")) or []], expected) if True else ([], 0)
    upd = {}
    if n:
        upd["enc"] = encrypt_json(secs)
    vers = doc.get("versions") or []
    vn = 0
    for v in vers:
        vs, k = fix(decrypt_json(v.get("enc")) or [], expected)
        if k:
            v["enc_repaired"] = encrypt_json(vs)
            vn += k
    if vn:
        upd["versions"] = vers
    if upd:
        db.medical_reports.update_one({"_id": doc["_id"]}, {"$set": upd})
        reports += 1
        sections += n + vn
print("comptes rendus corrigés:", reports, "sections:", sections)
