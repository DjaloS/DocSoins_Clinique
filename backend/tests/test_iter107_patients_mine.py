# Iteration 107 : GET /api/patients/mine (liste patients du médecin / secrétariat) + extend end_date invalide -> 400 avant step-up.
# Requiert `python tests/iter105_seed.py setup` (admin TEST) ; utilise les comptes de démonstration sans les modifier.
import sys

import requests
from bson import ObjectId

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
db = S.db
O = S.load()


def tok_email(email):
    u = db.users.find_one({"email": email})
    return {"Authorization": f"Bearer {S.tok(str(u['_id']))[0]}"}


DOC = tok_email("dr.diallo@keneya.gn")
SEC = tok_email("secretariat@keneya.gn")
PAT = tok_email("patient@keneya.gn")
M = f"{BASE}/api/patients/mine"


# Liste patients : contenu, tri, champs administratifs uniquement
def test_mine_doctor_list_sorted_admin_fields():
    r = requests.get(M, headers=DOC)
    assert r.status_code == 200, r.text
    d = r.json()
    names = [x["name"] for x in d["items"]]
    print(d["total"], names)
    assert d["total"] >= 6
    for n in ("Aissatou Bah", "Mamadou Camara", "Oumar Soumah"):
        assert n in names
    lv = [x["last_visit"] or "" for x in d["items"]]
    assert lv == sorted(lv, reverse=True)
    allowed = {"id", "name", "birth_date", "birth_date_approx", "phone_masked", "last_visit", "next_appointment"}
    for x in d["items"]:
        assert set(x) <= allowed, set(x) - allowed
        assert "+224" not in (x["phone_masked"] or "")
    a = next(x for x in d["items"] if x["name"] == "Aissatou Bah")
    assert a["phone_masked"] == "622 •• •• 56"


def test_mine_only_this_doctor_patients():
    doc = db.doctors.find_one({"user_id": str(db.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"])})
    pids = set(db.appointments.distinct("patient_id", {"doctor_id": doc["id"]}))
    ids = {x["id"] for x in requests.get(M, headers=DOC, params={"limit": 50}).json()["items"]}
    assert ids <= pids
    # doctor_id param must be ignored for a doctor
    r = requests.get(M, headers=DOC, params={"doctor_id": "TEST105-docA"})
    assert {x["id"] for x in r.json()["items"]} <= pids


# Recherche : nom, chiffres du téléphone, date de naissance
def test_mine_search():
    g = lambda q: [x["name"] for x in requests.get(M, headers=DOC, params={"q": q}).json()["items"]]  # noqa: E731
    assert g("aissa") == ["Aissatou Bah"]
    assert "Aissatou Bah" in g("14031992")
    assert "Aissatou Bah" in g("14/03/1992")
    assert "Mamadou Camara" in g("655987")
    assert g("zzzqqq") == []


def test_mine_filters_and_paging():
    up = requests.get(M, headers=DOC, params={"filter": "upcoming"}).json()
    assert all(x["next_appointment"] for x in up["items"])
    names = [x["name"] for x in up["items"]]
    assert "Mamadou Camara" in names and "Oumar Soumah" in names
    rec = requests.get(M, headers=DOC, params={"filter": "recent"}).json()
    assert "Fatoumata Sylla" not in [x["name"] for x in rec["items"]]  # last visit 40 days ago
    p = requests.get(M, headers=DOC, params={"limit": 2}).json()
    assert len(p["items"]) == 2 and p["has_more"] is True


def test_mine_secretary_same_list_and_patient_forbidden():
    a = {x["id"] for x in requests.get(M, headers=DOC, params={"limit": 50}).json()["items"]}
    r = requests.get(M, headers=SEC, params={"limit": 50})
    assert r.status_code == 200, r.text
    assert {x["id"] for x in r.json()["items"]} == a
    assert requests.get(M, headers=PAT).status_code in (401, 403)
    assert requests.get(M).status_code in (401, 403)


# Admin : end_date invalide -> 400 sans consommer le step-up
def test_extend_bad_end_date_400_step_up_kept():
    adm = O["admin"]
    db.users.update_one({"_id": ObjectId(adm)}, {"$set": {"step_up_until": S.iso(S.datetime.now(S.timezone.utc) + S.timedelta(minutes=5))}})
    name = db.users.find_one({"_id": ObjectId(O["docA"])})["name"]
    r = requests.post(f"{BASE}/api/admin/accounts/users/{O['docA']}/subscription",
                      json={"action": "extend", "end_date": "not-a-date", "reason": "TEST", "confirm_name": name},
                      headers={"Authorization": f"Bearer {S.tok(adm)[0]}"})
    assert r.status_code == 400, r.text
    assert "Date de fin invalide" in r.text
    assert "step_up_until" in db.users.find_one({"_id": ObjectId(adm)})
