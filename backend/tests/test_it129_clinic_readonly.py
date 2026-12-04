# Iteration 129: read-only regression checks for DocSoins Clinique (DEMO-ATLA) - doctor today/queue, nursing room, lab list
# Requires tokens: python3 /app/tests/gen_atla_tokens.py (writes /tmp/atla_tokens.json)
import json
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")


def _cookies(email):
    try:
        return {"access_token": json.load(open("/tmp/atla_tokens.json"))[email]["access"]}
    except Exception:
        pytest.skip("tokens missing: run python3 /app/tests/gen_atla_tokens.py")


# Doctor: today (appts + walkins) and queue
class TestDoctor:
    def test_doctor_today(self):
        r = requests.get(f"{BASE_URL}/api/clinic/doctor/today", cookies=_cookies("barry.medecin@atlantique.gn"))
        assert r.status_code == 200
        d = r.json()
        assert isinstance(d.get("appts"), list) and isinstance(d.get("walkins"), list)
        visit_ids = [a.get("visit_id") for a in d["appts"] + d["walkins"] if a.get("visit_id")]
        assert len(visit_ids) == len(set(visit_ids)), "a visit appears twice in Votre journée"

    def test_doctor_queue(self):
        r = requests.get(f"{BASE_URL}/api/clinic/doctor/queue", cookies=_cookies("barry.medecin@atlantique.gn"))
        assert r.status_code == 200
        assert isinstance(r.json().get("items"), list)


# Lab: list of requests for keita
class TestLab:
    def test_lab_requests(self):
        r = requests.get(f"{BASE_URL}/api/clinic/lab/requests", cookies=_cookies("keita.labo@atlantique.gn"))
        assert r.status_code == 200
