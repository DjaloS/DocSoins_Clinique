"""Tests étape B : assistant IA de compte rendu (brouillon, validation, réglages admin) et prochain rendez-vous.
Lancer : cd /app/backend && python -m pytest tests/test_reports_followup.py -o addopts="" -v
"""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
NOTES = ("Femme 28 ans, fièvre depuis 3 jours, TDR palu positif, pas d'allergie, artéméther-luméfantrine 3 jours, "
         "paracétamol, revoir à 72 h")


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    prof = db.doctors.find_one({"user_id": str(doc["_id"])})
    pid = db.users.insert_one({"email": f"test_rx_{uuid.uuid4().hex[:6]}@example.com", "name": "TEST Aminata Camara", "role": "patient",
                               "phone": "+224620112233", "token_version": 0, "birth_date": "1998-02-01"}).inserted_id
    now = datetime.now(timezone.utc)
    db.appointments.insert_one({"id": f"test-{uuid.uuid4()}", "doctor_id": prof["id"], "doctor_name": prof["name"], "patient_id": str(pid),
                                "patient_name": "TEST Aminata Camara", "date": now.strftime("%Y-%m-%d"), "start_time": "00:00",
                                "status": "ARRIVED", "type": "WALK_IN", "mode": "IN_PERSON"})
    saved_settings = db.ai_settings.find_one({"_id": "global"})
    saved_ai = prof.get("ai")
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": True}}, upsert=True)
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"ai": {"enabled": True, "quota": 50}}})
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"ai_terms_accepted_at": now.isoformat()}})
    start = now.isoformat()
    yield {"doc": doc, "did": prof["id"], "pid": str(pid), "pat": db.users.find_one({"_id": pid})}
    db.users.delete_one({"_id": pid})
    booked = [a["slot_id"] for a in db.appointments.find({"patient_id": str(pid), "slot_id": {"$ne": None}})]
    db.slots.update_many({"id": {"$in": booked}}, {"$set": {"is_booked": False}})
    for c in ("appointments", "medical_reports", "record_access_log"):
        db[c].delete_many({"patient_id": str(pid)})
    db.ai_usage.delete_many({"at": {"$gte": start}})
    if saved_settings:
        db.ai_settings.replace_one({"_id": "global"}, saved_settings)
    else:
        db.ai_settings.delete_one({"_id": "global"})
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"ai": saved_ai}} if saved_ai else {"$unset": {"ai": ""}})
    # restore doctor's AI terms acceptance exactly (was leaking before iteration 43)
    t = doc.get("ai_terms_accepted_at")
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"ai_terms_accepted_at": t}} if t else {"$unset": {"ai_terms_accepted_at": ""}})


def _draft(ctx, kind="compte_rendu", use_ai=True):
    return requests.post(f"{API}/reports/draft", headers=H(ctx["doc"]), timeout=120,
                         json={"patient_id": ctx["pid"], "kind": kind, "use_ai": use_ai, "motif": "Fièvre", "note": NOTES})


def test_example_draft_only_from_notes(ctx):
    r = _draft(ctx)
    assert r.status_code == 200, r.text
    d = r.json()
    sec = {s["title"]: s["content"] for s in d["sections"]}
    assert d["status"] == "DRAFT" and d["ai_generated"]
    assert "[À compléter]" in sec["Examen clinique"]
    assert "artéméther" in sec["Traitement"].lower()
    assert "Aminata" not in str(d["sections"])
    p = _draft(ctx, "resume_patient").json()
    assert p["status"] == "DRAFT" and len(p["sections"]) >= 4
    ctx["report"] = d


def test_unvalidated_draft_never_sent_nor_printed(ctx):
    rid = ctx["report"]["id"]
    assert requests.post(f"{API}/reports/{rid}/send", headers=H(ctx["doc"])).status_code == 409
    assert requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["doc"])).status_code == 409
    mine = requests.get(f"{API}/reports/patient/{ctx['pid']}", headers=H(ctx["pat"])).json()["items"]
    assert all(x["id"] != rid for x in mine)


def test_validate_then_send_and_versions(ctx):
    rid = ctx["report"]["id"]
    v = requests.post(f"{API}/reports/{rid}/validate", headers=H(ctx["doc"])).json()
    assert v["status"] == "VALIDATED" and v["signature_hash"] and len(v["versions"]) == 1
    assert requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["doc"])).status_code == 200
    assert requests.post(f"{API}/reports/{rid}/send", headers=H(ctx["doc"])).status_code == 200
    e = requests.put(f"{API}/reports/{rid}", headers=H(ctx["doc"]), json={"sections": [{"title": "Motif", "content": "x"}]}).json()
    assert e["status"] == "DRAFT" and e["version"] == 2


def test_ai_disabled_for_doctor_and_quota(ctx):
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai.enabled": False}})
    assert _draft(ctx).status_code == 403
    assert _draft(ctx, use_ai=False).status_code == 200
    assert requests.post(f"{API}/followup/suggest", headers=H(ctx["doc"]), json={"note": NOTES}).status_code == 403
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai.enabled": True, "ai.quota": 0}})
    r = _draft(ctx)
    assert r.status_code == 429 and "Quota mensuel atteint" in r.json()["detail"]
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai.quota": 50}})


def test_ai_suggestion_then_doctor_books_72h(ctx):
    s = requests.post(f"{API}/followup/suggest", headers=H(ctx["doc"]), json={"note": NOTES}, timeout=60).json()
    assert s["days"] == 3
    assert not db.appointments.find_one({"patient_id": ctx["pid"], "type": "FOLLOW_UP"})
    target = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%d")
    days = requests.get(f"{API}/followup/slots", headers=H(ctx["doc"]), params={"from_date": target}).json()["days"]
    assert days and days[0]["date"] >= target
    slot = days[0]["slots"][0]
    b = requests.post(f"{API}/followup/book", headers=H(ctx["doc"]), json={"patient_id": ctx["pid"], "slot_id": slot["id"], "fee_gnf": 0})
    assert b.status_code == 200, b.text
    a = b.json()
    assert a["type"] == "FOLLOW_UP" and a["status"] == "CONFIRMED" and a["payment_status"] == "FREE"
    again = requests.get(f"{API}/followup/slots", headers=H(ctx["doc"]), params={"from_date": slot["date"]}).json()["days"]
    assert all(x["id"] != slot["id"] for d in again for x in d["slots"])
    assert requests.post(f"{API}/followup/book", headers=H(ctx["doc"]), json={"patient_id": ctx["pid"], "slot_id": slot["id"], "fee_gnf": 0}).status_code == 400
    ctx["follow"] = a


def test_finish_without_followup(ctx):
    rec = {"patient_id": ctx["pid"], "allergies": [], "antecedents": "", "treatments": "", "vitals": {}}
    r = requests.post(f"{API}/consultations/finish", headers=H(ctx["doc"]),
                      json={"client_ref": uuid.uuid4().hex, "patient_id": ctx["pid"], "record": rec, "motif": "Fièvre"})
    assert r.status_code == 200
    assert db.appointments.find_one({"id": ctx["follow"]["id"]})["status"] == "CONFIRMED"


def test_patient_cancels_from_sms_link(ctx):
    import secrets
    import hashlib
    token = secrets.token_urlsafe(24)
    db.appointments.update_one({"id": ctx["follow"]["id"]}, {"$set": {"manage_token_hash": hashlib.sha256(token.encode()).hexdigest()}})
    m = requests.get(f"{API}/followup/manage/{token}").json()
    assert m["status"] == "CONFIRMED" and m["cancel_block"] is None
    assert requests.post(f"{API}/followup/manage/{token}/cancel").status_code == 200
    a = db.appointments.find_one({"id": ctx["follow"]["id"]})
    assert a["status"] == "CANCELLED" and not db.slots.find_one({"id": a["slot_id"]})["is_booked"]
    assert requests.get(f"{API}/followup/manage/bad-token").status_code == 404
