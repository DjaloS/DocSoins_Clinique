"""Iteration 43 — Step B extra coverage: AI guards (global/terms), ai_usage privacy, templates CRUD, report lifecycle seen by
patient/secretary/other doctor, follow-up slots horizon, paid follow-up, manage link move/48h rule.
Run: cd /app/backend && python -m pytest tests/test_iter43_reports_followup_extra.py -o addopts="" -v
"""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from auth import create_access_token  # noqa: E402

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
NAME = "TEST Mariama Soumah"
NOTES = ("Mariama Soumah 620 99 88 77, femme 28 ans, fièvre depuis 3 jours, TDR palu positif, pas d'allergie, "
         "artéméther-luméfantrine 3 jours, paracétamol, revoir à 72 h")
TODO = "[À compléter]"


def H(u):
    u = db.users.find_one({"_id": u["_id"]})
    return {"Authorization": f"Bearer {create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0))}"}


def tok_hash(t):
    return hashlib.sha256(t.encode()).hexdigest()


@pytest.fixture(scope="module")
def ctx():
    doc = db.users.find_one({"email": "dr.diallo@keneya.gn"})
    sec = db.users.find_one({"email": "secretariat@keneya.gn"})
    prof = db.doctors.find_one({"user_id": str(doc["_id"])})
    other = db.doctors.find_one({"user_id": {"$ne": str(doc["_id"])}, "is_verified_by_admin": True})
    other_user = db.users.find_one({"_id": __import__("bson").ObjectId(other["user_id"])}) if other else None
    pid = db.users.insert_one({"email": f"test_i43_{uuid.uuid4().hex[:6]}@example.com", "name": NAME, "role": "patient",
                               "phone": "+224620998877", "token_version": 0, "birth_date": "1998-02-01"}).inserted_id
    now = datetime.now(timezone.utc)
    db.appointments.insert_one({"id": f"test-{uuid.uuid4()}", "doctor_id": prof["id"], "doctor_name": prof["name"], "patient_id": str(pid),
                                "patient_name": NAME, "date": now.strftime("%Y-%m-%d"), "start_time": "00:00",
                                "status": "ARRIVED", "type": "WALK_IN", "mode": "IN_PERSON"})
    saved = {"settings": db.ai_settings.find_one({"_id": "global"}), "ai": prof.get("ai"), "tpl": prof.get("report_templates"),
             "terms": doc.get("ai_terms_accepted_at")}
    pre_slot_ids = set(s["id"] for s in db.slots.find({"doctor_id": prof["id"]}, {"id": 1}))
    start = now.isoformat()
    yield {"doc": doc, "sec": sec, "did": prof["id"], "pid": str(pid), "pat": db.users.find_one({"_id": pid}),
           "other": other, "other_user": other_user}
    # ---- teardown: restore everything exactly
    booked = [a["slot_id"] for a in db.appointments.find({"patient_id": str(pid), "slot_id": {"$ne": None}})]
    db.slots.update_many({"id": {"$in": booked}}, {"$set": {"is_booked": False}})
    for c in ("appointments", "medical_reports", "record_access_log", "patient_records"):
        db[c].delete_many({"patient_id": str(pid)})
    db.users.delete_one({"_id": pid})
    db.ai_usage.delete_many({"at": {"$gte": start}})
    horizon = (now + timedelta(days=28)).strftime("%Y-%m-%d")
    db.slots.delete_many({"doctor_id": prof["id"], "date": {"$gt": horizon}, "is_booked": False, "id": {"$nin": list(pre_slot_ids)}})
    if saved["settings"]:
        db.ai_settings.replace_one({"_id": "global"}, saved["settings"])
    else:
        db.ai_settings.delete_one({"_id": "global"})
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"ai": saved["ai"]}} if saved["ai"] else {"$unset": {"ai": ""}})
    db.doctors.update_one({"id": prof["id"]}, {"$set": {"report_templates": saved["tpl"]}} if saved["tpl"] else {"$unset": {"report_templates": ""}})
    db.users.update_one({"_id": doc["_id"]}, {"$set": {"ai_terms_accepted_at": saved["terms"]}} if saved["terms"] else {"$unset": {"ai_terms_accepted_at": ""}})


def draft(ctx, kind="compte_rendu", use_ai=True, **kw):
    return requests.post(f"{API}/reports/draft", headers=H(ctx["doc"]), timeout=120,
                         json={"patient_id": ctx["pid"], "kind": kind, "use_ai": use_ai, "motif": "Fièvre", "note": NOTES, **kw})


def ai_on(ctx, terms=True):
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": True}}, upsert=True)
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai": {"enabled": True, "quota": 50}}})
    if terms:
        db.users.update_one({"_id": ctx["doc"]["_id"]}, {"$set": {"ai_terms_accepted_at": datetime.now(timezone.utc).isoformat()}})
    else:
        db.users.update_one({"_id": ctx["doc"]["_id"]}, {"$unset": {"ai_terms_accepted_at": ""}})


# --- AI guards
def test_global_off_blocks_ai_but_manual_ok(ctx):
    db.ai_settings.update_one({"_id": "global"}, {"$set": {"enabled": False}}, upsert=True)
    db.doctors.update_one({"id": ctx["did"]}, {"$set": {"ai": {"enabled": True, "quota": 50}}})
    assert draft(ctx).status_code == 403
    assert requests.post(f"{API}/followup/suggest", headers=H(ctx["doc"]), json={"note": NOTES}).status_code == 403
    r = draft(ctx, use_ai=False)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "DRAFT" and d["ai_generated"] is False
    assert all(s["content"] == TODO for s in d["sections"])
    assert [s["title"] for s in d["sections"]][0] == "Motif"


def test_terms_required(ctx):
    ai_on(ctx, terms=False)
    r = draft(ctx)
    assert r.status_code == 403 and r.json()["detail"] == "AI_TERMS_REQUIRED"


# --- AI draft (1 real call) with name/phone in notes; usage log privacy
def test_ai_draft_scrubs_name_phone_and_usage_log(ctx):
    ai_on(ctx)
    before = db.ai_usage.count_documents({"doctor_user_id": str(ctx["doc"]["_id"])})
    r = draft(ctx)
    assert r.status_code == 200, r.text
    d = r.json()
    blob = str(d["sections"]).lower()
    assert "mariama" not in blob and "soumah" not in blob and "99 88 77" not in blob
    sec = {s["title"]: s["content"] for s in d["sections"]}
    assert TODO in sec["Examen clinique"]
    assert d["ai_generated"] and d["status"] == "DRAFT"
    print("AI SECTIONS:", d["sections"])
    assert db.ai_usage.count_documents({"doctor_user_id": str(ctx["doc"]["_id"])}) == before + 1
    u = db.ai_usage.find_one({"doctor_user_id": str(ctx["doc"]["_id"])}, sort=[("at", -1)])
    assert set(u) - {"_id"} <= {"id", "doctor_user_id", "doctor_id", "doctor_name", "kind", "at", "day", "month", "est_credits"}
    assert "patient" not in str(u).lower() and "fièvre" not in str(u).lower()
    ctx["ai_report"] = d


# --- templates
def test_templates_crud_and_used_by_manual_draft(ctx):
    h = H(ctx["doc"])
    items = requests.get(f"{API}/reports/templates", headers=h).json()["items"]
    assert {i["kind"] for i in items} == {"compte_rendu", "resume_patient", "lettre_orientation", "certificat", "rapport_suivi"}
    assert requests.put(f"{API}/reports/templates/xxx", headers=h, json={"sections": ["A"]}).status_code == 404
    assert requests.put(f"{API}/reports/templates/certificat", headers=h, json={"sections": ["  ", ""]}).status_code == 400
    r = requests.put(f"{API}/reports/templates/certificat", headers=h, json={"sections": ["Objet", " Constat ", ""], "instructions": "bref"})
    assert r.status_code == 200
    c = next(i for i in r.json()["items"] if i["kind"] == "certificat")
    assert c["sections"] == ["Objet", "Constat"] and c["custom"] and c["instructions"] == "bref"
    m = draft(ctx, kind="certificat", use_ai=False).json()
    assert [s["title"] for s in m["sections"]] == ["Objet", "Constat"]
    r = requests.delete(f"{API}/reports/templates/certificat", headers=h)
    c = next(i for i in r.json()["items"] if i["kind"] == "certificat")
    assert not c["custom"] and c["sections"] == ["Objet du certificat", "Constatations", "Conclusion"]


# --- lifecycle vs patient/secretary/other doctor
def test_lifecycle_patient_view(ctx):
    h = H(ctx["doc"])
    rid = draft(ctx, use_ai=False).json()["id"]
    assert requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["pat"])).status_code == 409
    assert requests.post(f"{API}/reports/{rid}/send", headers=h).status_code == 409
    upd = requests.put(f"{API}/reports/{rid}", headers=h, json={"sections": [{"title": "Motif", "content": "Fièvre v1"}]}).json()
    assert upd["version"] == 1 and upd["status"] == "DRAFT"
    v = requests.post(f"{API}/reports/{rid}/validate", headers=h).json()
    assert v["status"] == "VALIDATED" and len(v["signature_hash"]) == 64
    assert requests.post(f"{API}/reports/{rid}/validate", headers=h).status_code == 409
    pl = requests.get(f"{API}/reports/patient/{ctx['pid']}", headers=H(ctx["pat"])).json()["items"]
    assert [x["id"] for x in pl] == [rid] and pl[0]["sections"][0]["content"] == "Fièvre v1"
    doc = requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["pat"]))
    assert doc.status_code == 200 and doc.json()["validated_version"] == 1
    s = requests.post(f"{API}/reports/{rid}/send", headers=h)
    assert s.status_code == 200
    assert db.medical_reports.find_one({"id": rid})["status"] == "SENT"
    e = requests.put(f"{API}/reports/{rid}", headers=h, json={"sections": [{"title": "Motif", "content": "Fièvre v2"}]}).json()
    assert e["status"] == "DRAFT" and e["version"] == 2 and len(e["versions"]) == 1
    ctx["edited_rid"] = rid


def test_patient_still_sees_last_validated_version_after_edit(ctx):
    """Editing a validated/sent doc must not remove the signed v1 from the patient's DMP."""
    rid = ctx["edited_rid"]
    pl = requests.get(f"{API}/reports/patient/{ctx['pid']}", headers=H(ctx["pat"])).json()["items"]
    assert any(x["id"] == rid for x in pl), "BUG: validated v1 disappeared from patient DMP once doctor edits (v2 DRAFT)"


def test_revalidate_v2_versions(ctx):
    rid = ctx["edited_rid"]
    v = requests.post(f"{API}/reports/{rid}/validate", headers=H(ctx["doc"])).json()
    assert v["status"] == "VALIDATED" and [x["version"] for x in v["versions"]] == [1, 2]
    d = requests.get(f"{API}/reports/{rid}/document", headers=H(ctx["pat"])).json()
    assert d["validated_version"] == 2 and d["sections"][0]["content"] == "Fièvre v2"


def test_secretary_and_unlinked_doctor_denied(ctx):
    assert requests.get(f"{API}/reports/patient/{ctx['pid']}", headers=H(ctx["sec"])).status_code == 403
    if ctx["other_user"]:
        r = requests.post(f"{API}/reports/draft", headers=H(ctx["other_user"]),
                          json={"patient_id": ctx["pid"], "kind": "compte_rendu", "use_ai": False})
        assert r.status_code in (402, 403), r.text
        rid = ctx["edited_rid"]
        assert requests.post(f"{API}/reports/{rid}/send", headers=H(ctx["other_user"])).status_code in (402, 403, 404)


# --- follow-up slots
def test_slots_beyond_horizon_generated(ctx):
    target = (datetime.now(timezone.utc) + timedelta(days=40)).strftime("%Y-%m-%d")
    r = requests.get(f"{API}/followup/slots", headers=H(ctx["doc"]), params={"from_date": target})
    assert r.status_code == 200
    j = r.json()
    assert len(j["days"]) == 3 and all(d["date"] >= target for d in j["days"])
    assert j["default_fee_gnf"] == 150000
    assert all(not s["is_booked"] for d in j["days"] for s in d["slots"])


def test_slots_past_date_only_future(ctx):
    r = requests.get(f"{API}/followup/slots", headers=H(ctx["doc"]), params={"from_date": "2020-01-01"})
    assert r.status_code == 200
    now = datetime.now(timezone.utc)
    for d in r.json()["days"]:
        for s in d["slots"]:
            assert datetime.strptime(f"{s['date']} {s['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) > now


def test_slots_bad_date_format(ctx):
    r = requests.get(f"{API}/followup/slots", headers=H(ctx["doc"]), params={"from_date": "31/12/2026"})
    assert r.status_code in (400, 422), f"invalid from_date returns {r.status_code}"


# --- booking validation and paid follow-up
def test_book_validation_and_paid(ctx):
    h = H(ctx["doc"])
    target = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%d")
    days = requests.get(f"{API}/followup/slots", headers=h, params={"from_date": target}).json()["days"]
    slot = days[0]["slots"][0]
    assert requests.post(f"{API}/followup/book", headers=h, json={"patient_id": ctx["pid"], "slot_id": slot["id"], "fee_gnf": -1}).status_code == 422
    assert requests.post(f"{API}/followup/book", headers=h, json={"patient_id": str(ctx["sec"]["_id"]), "slot_id": slot["id"], "fee_gnf": 0}).status_code in (403, 404)
    if ctx["other"]:
        os_ = db.slots.find_one({"doctor_id": ctx["other"]["id"], "is_booked": False})
        if os_:
            assert requests.post(f"{API}/followup/book", headers=h, json={"patient_id": ctx["pid"], "slot_id": os_["id"], "fee_gnf": 0}).status_code == 400
    b = requests.post(f"{API}/followup/book", headers=h, json={"patient_id": ctx["pid"], "slot_id": slot["id"], "fee_gnf": 25000})
    assert b.status_code == 200, b.text
    a = b.json()
    assert a["type"] == "FOLLOW_UP" and a["status"] == "CONFIRMED" and a["fee_gnf"] == 25000
    assert a.get("payment_status") != "FREE" and "manage_token_hash" not in a
    assert a["sms"] == "simulated"
    stored = db.appointments.find_one({"id": a["id"]})
    assert stored["manage_token_hash"] and stored["last_notification"]["kind"] == "followup"
    assert db.slots.find_one({"id": slot["id"]})["is_booked"]
    ctx["paid"] = a


# --- manage link: GET, move (>48h), 48h block
def test_manage_move_and_block(ctx):
    token = secrets.token_urlsafe(24)
    db.appointments.update_one({"id": ctx["paid"]["id"]}, {"$set": {"manage_token_hash": tok_hash(token)}})
    m = requests.get(f"{API}/followup/manage/{token}").json()
    assert m["fee_gnf"] == 25000 and m["move_block"] is None and m["slots"]
    assert "patient_name" not in m and "patient_id" not in m
    far = [s for s in m["slots"] if datetime.strptime(f"{s['date']} {s['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
           > datetime.now(timezone.utc) + timedelta(hours=72)]
    target = far[0]
    old_slot = ctx["paid"]["slot_id"]
    mv = requests.post(f"{API}/followup/manage/{token}/move", json={"slot_id": target["id"]})
    assert mv.status_code == 200, mv.text
    assert mv.json()["date"] == target["date"] and mv.json()["start_time"] == target["start_time"]
    assert not db.slots.find_one({"id": old_slot})["is_booked"] and db.slots.find_one({"id": target["id"]})["is_booked"]
    assert requests.post(f"{API}/followup/manage/{token}/move", json={"slot_id": "nope"}).status_code == 400
    # within 48 h -> blocked
    soon = (datetime.now(timezone.utc) + timedelta(hours=24))
    db.appointments.update_one({"id": ctx["paid"]["id"]}, {"$set": {"date": soon.strftime("%Y-%m-%d"), "start_time": soon.strftime("%H:%M")}})
    m2 = requests.get(f"{API}/followup/manage/{token}").json()
    assert m2["move_block"] and "48" in m2["move_block"] and m2["slots"] == []
    assert requests.post(f"{API}/followup/manage/{token}/cancel").status_code == 400
    assert requests.post(f"{API}/followup/manage/{token}/move", json={"slot_id": target["id"]}).status_code == 400
    assert requests.post(f"{API}/followup/manage/bad/cancel").status_code == 404
    assert requests.post(f"{API}/followup/manage/bad/move", json={"slot_id": "x"}).status_code == 404
