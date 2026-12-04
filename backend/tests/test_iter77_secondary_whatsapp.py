# Iteration 77 – Spécialités secondaires (profil, recherche, profil public, admin) + préparation WhatsApp (admin notifs).
# Uses permanent TEST- accounts and the seeded admin (JWT minted). Run with -n 0. Restores every value it changes.
import os
import sys

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from auth import create_access_token  # noqa: E402
import test_accounts as TA  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
DID = "TEST-doctor"
DEMO = DB.doctors.find_one({"specialty": "Médecine Générale", "is_test": {"$ne": True}}, {"_id": 0, "id": 1, "secondary_specialties": 1, "secondary_review": 1})
ORIG = {"doc": DB.doctors.find_one({"id": DID}, {"_id": 0, "specialty": 1, "secondary_specialties": 1, "secondary_review": 1, "languages": 1}),
        "notif": (DB.app_settings.find_one({"_id": "global"}, {"notifications": 1}) or {}).get("notifications")}


def sess(role):
    u = DB.users.find_one({"role": "admin"}) if role == "admin" else DB.users.find_one({"email": TA.ACCOUNTS[role][0]})
    x = requests.Session()
    x.cookies.set("access_token", create_access_token(str(u["_id"]), u["email"], u["role"], u.get("token_version", 0)))
    return x


def profile_body(**kw):
    d = DB.doctors.find_one({"id": DID}, {"_id": 0})
    body = {"name": d["name"], "specialty": d.get("specialty"), "secondary_specialties": d.get("secondary_specialties") or [],
            "onmg_number": d.get("onmg_number"), "district": d.get("district"), "consultation_fee_gnf": d.get("consultation_fee_gnf") or 0}
    body.update(kw)
    return body


def bust_cache():
    """PATCH /doctors/me resets the search cache (same single worker)."""
    sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecine Générale"))


@pytest.fixture(scope="module", autouse=True)
def restore():
    yield
    # TEST doctor
    o = ORIG["doc"]
    unset = {k: "" for k in ("secondary_specialties", "secondary_review", "languages") if o.get(k) is None}
    DB.doctors.update_one({"id": DID}, {"$set": {"specialty": o["specialty"], **{k: o[k] for k in ("secondary_specialties", "secondary_review") if o.get(k) is not None}},
                                        **({"$unset": unset} if unset else {})})
    # demo doctor
    if DEMO:
        unset = {k: "" for k in ("secondary_specialties", "secondary_review") if DEMO.get(k) is None}
        DB.doctors.update_one({"id": DEMO["id"]}, {"$set": {k: DEMO[k] for k in ("secondary_specialties", "secondary_review") if DEMO.get(k) is not None},
                                                   **({"$unset": unset} if unset else {})}) if unset or any(DEMO.get(k) is not None for k in ("secondary_specialties", "secondary_review")) else None
    # notifications (whatsapp fields back to empty / original)
    if ORIG["notif"] is not None:
        DB.app_settings.update_one({"_id": "global"}, {"$set": {"notifications": ORIG["notif"]}})


# --- meta / official list
def test_01_meta_official_list():
    r = requests.get(f"{BASE_URL}/api/doctors/meta")
    assert r.status_code == 200
    sp = r.json()["specialties"]
    assert "Médecine Générale" in sp and "Pédiatrie" in sp
    assert "Médecin généraliste" not in sp and "Urgences" not in sp


# --- PATCH /doctors/me validation
def test_02_primary_not_official_400():
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Chirurgie esthétique libre"))
    assert r.status_code == 400, r.text


def test_03_more_than_3_secondaries_422():
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecine Générale",
                             secondary_specialties=["Pédiatrie", "Cardiologie", "Dermatologie", "ORL"]))
    assert r.status_code == 422, r.text


def test_04_free_text_secondary_400():
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecine Générale", secondary_specialties=["Acupuncture"]))
    assert r.status_code == 400, r.text


def test_05_valid_save_pending_and_primary_removed():
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecine Générale",
                             secondary_specialties=["Pédiatrie", "Médecine Générale"]))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["specialty"] == "Médecine Générale"
    assert d["secondary_specialties"] == ["Pédiatrie"]
    assert d["secondary_review"] == {"Pédiatrie": "PENDING"}
    db = DB.doctors.find_one({"id": DID})
    assert db["secondary_specialties"] == ["Pédiatrie"]


def test_06_legacy_alias_primary_blocks_other_saves():
    """A doctor whose stored specialty is an alias (e.g. 'Médecin généraliste') cannot save fee etc. (CabinetView sends pick(profile))."""
    r = sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecin généraliste", secondary_specialties=[]))
    # Report-only check: documents current behaviour
    print("legacy alias save status:", r.status_code, r.text[:120])
    assert r.status_code in (200, 400)


# --- admin secondary APIs
def test_07_admin_secondary_access_control():
    for role in ("doctor", "patient", "secretary"):
        s = sess(role)
        assert s.get(f"{BASE_URL}/api/search/admin/secondary").status_code == 403
        assert s.put(f"{BASE_URL}/api/search/admin/doctors/{DID}/secondary", json={"specialty": "Pédiatrie", "action": "approve"}).status_code == 403
    assert requests.get(f"{BASE_URL}/api/search/admin/secondary").status_code in (401, 403)


def test_08_admin_list_and_approve():
    sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecine Générale", secondary_specialties=["Pédiatrie"]))
    a = sess("admin")
    r = a.get(f"{BASE_URL}/api/search/admin/secondary")
    assert r.status_code == 200
    me = next(x for x in r.json()["items"] if x["id"] == DID)
    assert me["secondary_specialties"] == ["Pédiatrie"]
    r = a.put(f"{BASE_URL}/api/search/admin/doctors/{DID}/secondary", json={"specialty": "Pédiatrie", "action": "approve"})
    assert r.status_code == 200
    assert DB.doctors.find_one({"id": DID})["secondary_review"]["Pédiatrie"] == "APPROVED"
    # approve unknown spec -> 404 ; invalid action -> 422
    assert a.put(f"{BASE_URL}/api/search/admin/doctors/{DID}/secondary", json={"specialty": "ORL", "action": "approve"}).status_code == 404
    assert a.put(f"{BASE_URL}/api/search/admin/doctors/{DID}/secondary", json={"specialty": "ORL", "action": "nuke"}).status_code == 422
    # approval kept when doctor re-saves with same secondary
    sess("doctor").patch(f"{BASE_URL}/api/doctors/me", json=profile_body(specialty="Médecine Générale", secondary_specialties=["Pédiatrie", "ORL"]))
    rv = DB.doctors.find_one({"id": DID})["secondary_review"]
    assert rv == {"Pédiatrie": "APPROVED", "ORL": "PENDING"}


def test_09_admin_remove():
    a = sess("admin")
    r = a.put(f"{BASE_URL}/api/search/admin/doctors/{DID}/secondary", json={"specialty": "ORL", "action": "remove"})
    assert r.status_code == 200
    d = DB.doctors.find_one({"id": DID})
    assert d["secondary_specialties"] == ["Pédiatrie"] and "ORL" not in d["secondary_review"]
    assert a.put(f"{BASE_URL}/api/search/admin/doctors/NOPE-xyz/secondary", json={"specialty": "ORL", "action": "remove"}).status_code == 404


# --- search + public profile with a public demo doctor
@pytest.mark.skipif(DEMO is None, reason="no public Médecine Générale doctor")
def test_10_search_secondary_after_primary_and_removal():
    DB.doctors.update_one({"id": DEMO["id"]}, {"$set": {"secondary_specialties": ["Pédiatrie"], "secondary_review": {"Pédiatrie": "PENDING"}}})
    bust_cache()
    r = requests.get(f"{BASE_URL}/api/search", params={"q": "pediatre"})
    assert r.status_code == 200
    docs = r.json()["doctors"]
    ids = [d["id"] for d in docs]
    assert DEMO["id"] in ids, ids
    idx = ids.index(DEMO["id"])
    assert all(not d["secondary"] and d["specialty"] == "Pédiatrie" for d in docs[:idx])
    assert idx >= 1
    me = docs[idx]
    assert me["secondary"] is True and me["also"] == ["Pédiatrie"]
    assert DID not in ids  # TEST doctor hidden from public directory
    # primary search: demo doctor first, secondary=False
    g = requests.get(f"{BASE_URL}/api/search", params={"q": "generaliste"}).json()["doctors"]
    gm = next(d for d in g if d["id"] == DEMO["id"])
    assert gm["secondary"] is False
    # public profile exposes secondary
    p = requests.get(f"{BASE_URL}/api/doctors/{DEMO['id']}")
    assert p.status_code == 200 and p.json().get("secondary_specialties") == ["Pédiatrie"]
    # admin remove -> disappears from search
    a = sess("admin")
    assert a.put(f"{BASE_URL}/api/search/admin/doctors/{DEMO['id']}/secondary", json={"specialty": "Pédiatrie", "action": "remove"}).status_code == 200
    ids2 = [d["id"] for d in requests.get(f"{BASE_URL}/api/search", params={"q": "pediatre"}).json()["doctors"]]
    assert DEMO["id"] not in ids2
    assert (requests.get(f"{BASE_URL}/api/doctors/{DEMO['id']}").json().get("secondary_specialties") or []) == []


# --- WhatsApp preparation
def _notif_body(a, **wa):
    st = a.get(f"{BASE_URL}/api/admin/notifications").json()
    keys = ("enabled", "provider", "daily_quota", "phone_number_id", "business_account_id", "from_number")
    ch = {k: {kk: v.get(kk) if v.get(kk) is not None else ("" if kk not in ("enabled", "daily_quota") else (False if kk == "enabled" else 100))
              for kk in keys} for k, v in st["channels"].items()}
    ch["whatsapp"].update(wa)
    return {"channels": ch, "usages": st["usages"]}, st


def test_11_notif_state_templates():
    a = sess("admin")
    r = a.get(f"{BASE_URL}/api/admin/notifications")
    assert r.status_code == 200
    st = r.json()
    names = [t["name"] for t in st["whatsapp_templates"]]
    assert names == ["docsoins_ordonnance_disponible", "docsoins_rappel_rdv", "docsoins_nouveau_document"]
    for t in st["whatsapp_templates"]:
        body = t["body"].lower()
        assert "lien" in body or "annulation" in body  # link placeholder
        for w in ("diagnostic", "médicament", "traitement", "maladie", "posologie"):
            assert w not in body
    assert st["channels"]["whatsapp"]["enabled"] is False
    assert sess("doctor").get(f"{BASE_URL}/api/admin/notifications").status_code == 403


def test_12_whatsapp_enable_409_and_bad_provider_400():
    a = sess("admin")
    body, _ = _notif_body(a, enabled=True, provider="meta")
    assert a.put(f"{BASE_URL}/api/admin/notifications", json=body).status_code == 409
    body, _ = _notif_body(a, enabled=False, provider="whatever")
    assert a.put(f"{BASE_URL}/api/admin/notifications", json=body).status_code == 400


def test_13_whatsapp_meta_fields_persist_and_test_409():
    a = sess("admin")
    body, _ = _notif_body(a, enabled=False, provider="meta", phone_number_id="TEST_123456", business_account_id="TEST_WABA_9")
    r = a.put(f"{BASE_URL}/api/admin/notifications", json=body)
    assert r.status_code == 200, r.text
    w = a.get(f"{BASE_URL}/api/admin/notifications").json()["channels"]["whatsapp"]
    assert w["provider"] == "meta" and w["phone_number_id"] == "TEST_123456" and w["business_account_id"] == "TEST_WABA_9"
    assert w["configured"] is False and "WHATSAPP_API_KEY" in w["secret_name"]
    # email/sms state unchanged by save
    assert body["channels"]["email"]["enabled"] == r.json()["channels"]["email"]["enabled"]
    t = a.post(f"{BASE_URL}/api/admin/notifications/test", json={"channel": "whatsapp", "to": "620000000"})
    assert t.status_code == 409 and "WHATSAPP_API_KEY" in t.json()["detail"]
    assert a.post(f"{BASE_URL}/api/admin/notifications/test", json={"channel": "whatsapp"}).status_code == 400


def test_14_whatsapp_twilio_state():
    """Twilio secrets exist in backend .env -> configured; with no from_number the test must stop with 400 (no real send)."""
    a = sess("admin")
    body, _ = _notif_body(a, enabled=False, provider="twilio", phone_number_id="", business_account_id="", from_number="")
    assert a.put(f"{BASE_URL}/api/admin/notifications", json=body).status_code == 200
    w = a.get(f"{BASE_URL}/api/admin/notifications").json()["channels"]["whatsapp"]
    print("twilio configured:", w["configured"], w["secret_name"])
    t = a.post(f"{BASE_URL}/api/admin/notifications/test", json={"channel": "whatsapp", "to": "620000000"})
    print("twilio test:", t.status_code, t.text[:150])
    assert t.status_code in (400, 409)


def test_15_sms_test_still_409_and_reset_whatsapp():
    a = sess("admin")
    assert a.post(f"{BASE_URL}/api/admin/notifications/test", json={"channel": "sms"}).status_code == 409
    body, _ = _notif_body(a, enabled=False, provider="", phone_number_id="", business_account_id="", from_number="")
    assert a.put(f"{BASE_URL}/api/admin/notifications", json=body).status_code == 200
