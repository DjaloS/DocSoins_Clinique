# Iteration 75 – Partie 4 (envoi des documents au patient), Partie 5 (recherche intelligente), Retouche 4 (paiement tardif reporté).
# Uses permanent TEST- accounts. Run with -n 0. Cleans up only what it creates.
import hashlib
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402
import test_accounts as TA  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ACC = TA.setup()
PID = ACC["patient"]["uid"]
DID = "TEST-doctor"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
TOMORROW = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
ITEM = {"name": "TEST_Amoxicilline 500 mg", "off_catalog": True, "unit": "gélule",
        "intakes": {"morning": 1, "noon": 0, "evening": 1, "bedtime": 0}, "duration_days": 7}
ST = {"appts": [], "consults": [], "rx": [], "reports": [], "deliveries": [], "invoices": [], "share": False,
      "journals_before": {j["date"] for j in DB.daily_cash_journals.find({"doctor_id": DID}, {"date": 1})}}


def sess(role):
    if role == "admin":
        u = DB.users.find_one({"role": "admin"})
    else:
        u = DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


@pytest.fixture(scope="module", autouse=True)
def setup_cleanup():
    if not DB.record_shares.find_one({"patient_id": PID, "doctor_id": DID, "active": True}):
        DB.record_shares.insert_one({"patient_id": PID, "doctor_id": DID, "active": True, "basis": "share", "is_test": True,
                                     "created_at": datetime.now(timezone.utc).isoformat()})
        ST["share"] = True
    notif_before = {n["id"] for n in DB.notifications.find({"user_id": PID}, {"id": 1})}
    pdocs_before = {n["id"] for n in DB.patient_documents.find({"patient_id": PID}, {"id": 1})}
    yield
    DB.appointments.delete_many({"id": {"$in": ST["appts"]}})
    inv = [i["id"] for i in DB.invoices.find({"appointment_id": {"$in": ST["appts"]}}, {"id": 1})] + ST["invoices"]
    DB.invoices.delete_many({"id": {"$in": inv}})
    DB.receipts.delete_many({"invoice_id": {"$in": inv}})
    DB.consultations.delete_many({"id": {"$in": ST["consults"]}})
    DB.consultation_versions.delete_many({"consultation_id": {"$in": ST["consults"]}})
    DB.prescriptions.delete_many({"client_ref": {"$in": ST["rx"]}})
    DB.medical_reports.delete_many({"id": {"$in": ST["reports"]}})
    DB.deliveries.delete_many({"appointment_id": {"$in": ST["appts"]}})
    DB.deliveries.delete_many({"id": {"$in": ST["deliveries"]}})
    DB.notifications.delete_many({"user_id": PID, "id": {"$nin": list(notif_before)}, "kind": "document"})
    DB.patient_documents.delete_many({"patient_id": PID, "id": {"$nin": list(pdocs_before)}})
    for d in (TODAY, TOMORROW):
        if d not in ST["journals_before"]:
            DB.daily_cash_journals.delete_many({"doctor_id": DID, "date": d})
    if ST["share"]:
        DB.record_shares.delete_many({"patient_id": PID, "doctor_id": DID, "is_test": True})


@pytest.fixture(scope="module")
def doc():
    return sess("doctor")


def make_appt(status="ARRIVED", t="09:00"):
    aid = f"TEST_iter75_{uuid.uuid4().hex[:8]}"
    DB.appointments.insert_one({"id": aid, "doctor_id": DID, "patient_id": PID, "patient_name": TA.ACCOUNTS["patient"][1],
                                "date": TODAY, "start_time": t, "end_time": None, "mode": "IN_PERSON",
                                "status": status, "fee_gnf": 100000, "payment_status": "PENDING", "created_at": datetime.now(timezone.utc).isoformat()})
    ST["appts"].append(aid)
    return aid


# Partie 4 setup: completed consult with rx + validated report + receipt
def test_01_setup_completed_consult(doc):
    aid = make_appt()
    cref = uuid.uuid4().hex
    ST["rx"].append(cref)
    rx = doc.post(f"{BASE_URL}/api/prescriptions", json={"patient_id": PID, "patient_name": TA.ACCOUNTS["patient"][1], "items": [ITEM],
                                                          "client_ref": cref, "appointment_id": aid})
    assert rx.status_code == 200, rx.text
    ST["rx_id"] = rx.json()["id"]
    r = doc.post(f"{BASE_URL}/api/reports/draft", json={"patient_id": PID, "kind": "compte_rendu", "use_ai": False, "motif": "TEST75 motif",
                 "note": "TEST75 histoire", "rx_client_refs": [cref], "consult_ref": uuid.uuid4().hex})
    assert r.status_code == 200, r.text
    ST["rep_id"] = r.json()["id"]
    ST["reports"].append(ST["rep_id"])
    v = doc.post(f"{BASE_URL}/api/reports/{ST['rep_id']}/validate")
    assert v.status_code == 200, v.text
    f = doc.post(f"{BASE_URL}/api/consultations/finish", json={
        "client_ref": uuid.uuid4().hex, "patient_id": PID, "appointment_id": aid, "record": {"patient_id": PID, "vitals": {"poids": "70"}},
        "motif": "TEST75 motif", "note": "TEST75 note", "diagnosis": "TEST75 diag", "rx_client_refs": [cref]})
    assert f.status_code == 200, f.text
    ST["consults"].append(f.json()["id"])
    pay = doc.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": 100000, "amount_received_gnf": 100000,
                   "patient_name": "TEST_75", "patient_id": PID, "appointment_id": aid, "method": "CASH", "client_ref": str(uuid.uuid4())})
    assert pay.status_code == 200, pay.text
    a = DB.appointments.find_one({"id": aid})
    print("appt status", a["status"], a.get("completed_at"))
    assert a["status"] == "COMPLETED"
    ST["aid"] = aid


# Partie 4: GET options – docs, channels, history
def test_02_options(doc):
    r = doc.get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}")
    assert r.status_code == 200, r.text
    d = r.json()
    print(d["documents"], d["channels"])
    types = {x["type"] for x in d["documents"]}
    assert {"rx", "report", "receipt"} <= types
    ch = {c["id"]: c for c in d["channels"]}
    assert ch["portal"]["available"] is True
    assert ch["whatsapp"]["available"] is False and ch["sms"]["available"] is False
    assert ch["whatsapp"]["detail"] == "Non activé"
    ST["docs"] = d["documents"]
    ST["email_ok"] = ch["email"]["available"]


def test_03_non_completed_409_and_other_doctor_403(doc):
    aid = make_appt("ARRIVED", "11:00")
    assert doc.get(f"{BASE_URL}/api/deliveries/appointment/{aid}").status_code == 409
    assert sess("doctor2").get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").status_code == 403
    assert sess("patient").get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").status_code == 403


# Partie 4: send portal (+email if available), notification + patient_documents
def test_04_send(doc):
    chans = ["portal"] + (["email"] if ST["email_ok"] else [])
    r = doc.post(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}", json={"documents": [x["id"] for x in ST["docs"]], "channels": chans})
    assert r.status_code == 200, r.text
    d = r.json()
    print(d)
    assert "token_hash" not in d and "code_hash" not in d
    ST["dl"] = d["id"]
    n = DB.notifications.find_one({"user_id": PID, "title": "Nouveau document disponible"}, sort=[("created_at", -1)])
    assert n and "TEST75" not in n["body"]
    assert DB.patient_documents.count_documents({"patient_id": PID, "ref_id": {"$in": [x["id"] for x in ST["docs"]]}}) == len(ST["docs"])
    h = doc.get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").json()["history"]
    assert h and h[0]["id"] == ST["dl"]


def test_05_whatsapp_400(doc):
    r = doc.post(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}", json={"documents": [ST["docs"][0]["id"]], "channels": ["whatsapp"]})
    assert r.status_code == 400, r.text


# Partie 4: resend with latest version, also after simulated date 2 days back
def test_06_resend_latest_version(doc):
    up = doc.put(f"{BASE_URL}/api/reports/{ST['rep_id']}", json={"sections": [{"title": "Conclusion", "content": "TEST75_v2"}]})
    print("update", up.status_code, up.text[:150])
    v = doc.post(f"{BASE_URL}/api/reports/{ST['rep_id']}/validate")
    print("revalidate", v.status_code, v.text[:150])
    r = doc.post(f"{BASE_URL}/api/deliveries/{ST['dl']}/resend")
    assert r.status_code == 200, r.text
    labels = [x["label"] for x in r.json()["documents"]]
    print("resend labels", labels)
    assert r.json()["resent_of"] == ST["dl"]
    if v.status_code == 200:
        assert any("v2" in lbl for lbl in labels if lbl.startswith("Compte"))


def test_07_resend_after_two_days(doc):
    past = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    DB.appointments.update_one({"id": ST["aid"]}, {"$set": {"date": past}})
    try:
        r = doc.post(f"{BASE_URL}/api/deliveries/{ST['dl']}/resend")
        assert r.status_code == 200, r.text
        types = sorted(x["type"] for x in r.json()["documents"])
        print("resend after 2 days types", types)
        assert types == sorted(x["type"] for x in ST["docs"]), f"documents lost on late resend: {types}"
    finally:
        DB.appointments.update_one({"id": ST["aid"]}, {"$set": {"date": TODAY}})


# Partie 4: secretary only receipt
def test_08_secretary_receipt_only():
    s = sess("secretary")
    d = s.get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").json()
    assert [x["type"] for x in d["documents"]] == ["receipt"]
    r = s.post(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}", json={"documents": [ST["rx_id"]], "channels": ["portal"]})
    assert r.status_code == 403
    rec = d["documents"][0]["id"]
    r2 = s.post(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}", json={"documents": [rec], "channels": ["portal"]})
    assert r2.status_code == 200, r2.text
    assert s.post(f"{BASE_URL}/api/deliveries/{ST['dl']}/resend").status_code == 403


# Partie 4: patient mine + doc payload
def test_09_patient_docs():
    p = sess("patient")
    items = p.get(f"{BASE_URL}/api/deliveries/mine").json()["items"]
    mine = [i for i in items if i["ref_id"] in {x["id"] for x in ST["docs"]}]
    assert len(mine) == len(ST["docs"])
    for i in mine:
        r = p.get(f"{BASE_URL}/api/deliveries/doc/{i['type']}/{i['ref_id']}")
        assert r.status_code == 200, (i["type"], r.text[:200])
        assert r.json()["data"]
    assert sess("doctor2").get(f"{BASE_URL}/api/deliveries/doc/rx/{ST['rx_id']}").status_code == 404


# Partie 4: shared link with known token/code
def test_10_shared_link():
    tok, code = secrets.token_urlsafe(24), "123456"
    h = lambda v: hashlib.sha256(v.encode()).hexdigest()  # noqa: E731
    did = f"TEST_dl_{uuid.uuid4().hex[:6]}"
    ST["deliveries"].append(did)
    DB.deliveries.insert_one({"id": did, "appointment_id": "TEST_none", "patient_id": PID, "doctor_id": DID,
                              "documents": [{"type": x["type"], "id": x["id"], "label": x["label"]} for x in ST["docs"]],
                              "channels": [], "token_hash": h(tok), "code_hash": h(code),
                              "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(), "attempts": 0, "opened_at": None})
    ok = requests.post(f"{BASE_URL}/api/deliveries/shared/{tok}", json={"code": code})
    assert ok.status_code == 200, ok.text
    assert len(ok.json()["documents"]) == len(ST["docs"])
    assert DB.deliveries.find_one({"id": did})["opened_at"]
    codes = [requests.post(f"{BASE_URL}/api/deliveries/shared/{tok}", json={"code": "000000"}).status_code for _ in range(6)]
    print("wrong codes", codes)
    assert codes[:5] == [400] * 5 and codes[5] == 429
    assert requests.post(f"{BASE_URL}/api/deliveries/shared/{tok}", json={"code": code}).status_code == 429
    assert requests.post(f"{BASE_URL}/api/deliveries/shared/badtoken", json={"code": code}).status_code == 410


# Partie 5: suggestions
@pytest.mark.parametrize("q,expect_first", [("medecin", "Médecin généraliste"), ("gyneco", "Gynécologue"), ("mal de dents", "Dentiste"),
                                            ("urgence", "Urgences"), ("pediatre", "Pédiatre"), ("generalist", "Médecin généraliste"),
                                            ("GYNÉCO", "Gynécologue"), ("pediatr", "Pédiatre"), ("dentist", "Dentiste")])
def test_11_suggest(q, expect_first):
    r = requests.get(f"{BASE_URL}/api/search/suggest", params={"q": q})
    assert r.status_code == 200
    d = r.json()
    print(q, [(s["label"], s["count"]) for s in d["specialties"]], len(d["doctors"]), len(d["establishments"]))
    assert d["specialties"] and d["specialties"][0]["label"].startswith(expect_first)
    if q in ("gyneco", "mal de dents"):
        assert len(d["specialties"]) == 1, d["specialties"]


def test_12_suggest_min_len():
    assert requests.get(f"{BASE_URL}/api/search/suggest", params={"q": "m"}).status_code == 422


def test_13_search_sections_and_perf():
    d = requests.get(f"{BASE_URL}/api/search", params={"q": "medecin generaliste"}).json()
    print("generaliste", d["specialty"], len(d["doctors"]), len(d["establishments"]), len(d["emergencies"]), d["ms"])
    assert d["specialty"]["id"] == "generaliste"
    assert all(x["specialty"] in ("Médecine Générale", "Médecin généraliste") for x in d["doctors"])
    assert d["ms"] < 300
    g = requests.get(f"{BASE_URL}/api/search", params={"q": "gyneco"}).json()
    assert all(x["specialty"].startswith("Gynécologie") for x in g["doctors"])
    u = requests.get(f"{BASE_URL}/api/search", params={"q": "urgence"}).json()
    print("urgences", u["emergencies"])
    assert u["doctors"] == [] and len(u["emergencies"]) >= 1


def test_14_search_place():
    d = requests.get(f"{BASE_URL}/api/search", params={"q": "pediatre ratoma"}).json()
    assert d["place"] == "Ratoma" and d["specialty"]["id"] == "pediatre"
    m = requests.get(f"{BASE_URL}/api/search", params={"q": "medecin generaliste", "where": "Matam"}).json()
    print("matam", m["in_place"], m["neighbors"], [x["district"] for x in m["doctors"]])
    assert m["place"] == "Matam" and m["in_place"] == 0 and set(m["neighbors"]) == {"Dixinn", "Matoto", "Ratoma"}
    t = requests.get(f"{BASE_URL}/api/search", params={"q": "medecin", "where": "ratma"}).json()
    print("typo place", t["place"])


def test_15_search_admin_access():
    for role in ("doctor", "patient", "secretary"):
        assert sess(role).get(f"{BASE_URL}/api/search/admin/specialties").status_code == 403
        assert sess(role).put(f"{BASE_URL}/api/search/admin/clinics/TEST-clinic", json={"type": "cabinet"}).status_code == 403
    a = sess("admin")
    r = a.get(f"{BASE_URL}/api/search/admin/specialties")
    assert r.status_code == 200 and len(r.json()["items"]) >= 10
    assert a.get(f"{BASE_URL}/api/search/admin/clinics").status_code == 200
    assert a.put(f"{BASE_URL}/api/search/admin/clinics/TEST_nope", json={"type": "cabinet"}).status_code == 404
    assert a.put(f"{BASE_URL}/api/search/admin/clinics/TEST-clinic", json={"type": "bad"}).status_code == 422


# Retouche 4: late payment after closure deferred to next day, still listed for original date
def test_16_late_payment(doc):
    aid = make_appt("COMPLETED", "15:00")
    aid0 = make_appt("COMPLETED", "08:00")
    p0 = doc.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": 50000, "amount_received_gnf": 50000,
                  "patient_name": "TEST_75b", "patient_id": PID, "appointment_id": aid0, "method": "CASH", "client_ref": str(uuid.uuid4())})
    assert p0.status_code == 200, p0.text
    j = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TODAY})
    if j["status"] != "CLOSED":
        c = doc.post(f"{BASE_URL}/api/billing/journal/close", json={"doctor_id": DID})
        assert c.status_code == 200, c.text
    p = doc.post(f"{BASE_URL}/api/billing/cash", json={"doctor_id": DID, "amount_gnf": 70000, "amount_received_gnf": 70000,
                 "patient_name": "TEST_75late", "patient_id": PID, "appointment_id": aid, "method": "CASH", "client_ref": str(uuid.uuid4())})
    assert p.status_code == 200, p.text
    inv = p.json()
    print("late inv", inv.get("date"), inv.get("original_date"), inv.get("late_note"))
    lst = doc.get(f"{BASE_URL}/api/billing/invoices", params={"doctor_id": DID, "date": TODAY})
    assert lst.status_code == 200, lst.text
    items = lst.json() if isinstance(lst.json(), list) else lst.json().get("items", [])
    me = next((i for i in items if i["id"] == inv["id"]), None)
    assert me, "late invoice not listed on original date"
    assert me.get("original_date") == TODAY and me.get("date") == TOMORROW
    jt = DB.daily_cash_journals.find_one({"doctor_id": DID, "date": TOMORROW})
    assert jt and jt["total_cash"] >= 70000


# Iter76: first-time GET options after appointment date moved 2 days back still lists rx/report/receipt
def test_07b_options_after_two_days(doc):
    past = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    DB.appointments.update_one({"id": ST["aid"]}, {"$set": {"date": past}})
    try:
        d = doc.get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").json()
        types = {x["type"] for x in d["documents"]}
        print("options after 2 days", d["documents"])
        assert {"rx", "report", "receipt"} <= types
        rep = next(x for x in d["documents"] if x["type"] == "report")
        assert rep["id"] == ST["rep_id"]
    finally:
        DB.appointments.update_one({"id": ST["aid"]}, {"$set": {"date": TODAY}})


# Iter76: secretary history only contains receipt-only deliveries
def test_08b_secretary_history_receipt_only():
    s = sess("secretary")
    d = s.get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").json()
    print("secretary history", [[x["type"] for x in h["documents"]] for h in d["history"]])
    assert d["history"], "secretary should see its own receipt delivery"
    assert all(all(x["type"] == "receipt" for x in h["documents"]) for h in d["history"])
    full = sess("doctor").get(f"{BASE_URL}/api/deliveries/appointment/{ST['aid']}").json()["history"]
    assert len(full) > len(d["history"])


# Iter76: Partie 5 neighbors multi-where (comma list)
def test_17_search_multi_where():
    m = requests.get(f"{BASE_URL}/api/search", params={"q": "medecin generaliste", "where": "Dixinn,Matoto,Ratoma"})
    assert m.status_code == 200, m.text
    d = m.json()
    print("multi", d["place"], d["in_place"], d["neighbors"], [x["district"] for x in d["doctors"]])
    assert d["place"] == "Dixinn, Matoto, Ratoma"
    assert d["neighbors"] == []
    assert d["in_place"] == sum(1 for x in d["doctors"] if x["district"] in ("Dixinn", "Matoto", "Ratoma"))
    if d["in_place"]:
        assert d["doctors"][0]["district"] in ("Dixinn", "Matoto", "Ratoma")
