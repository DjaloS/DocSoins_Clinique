# Iteration 101 : connexion téléphone en process (Turnstile neutralisé) -> jetons JSON. `python tests/iter101_login.py <num> <pays> <mdp>`
import json
import sys

sys.path.insert(0, "/app/backend/tests")
from test_iter101_phone_auth import inproc  # noqa: E402

r, tok = inproc("/api/auth/phone/login", {"phone": sys.argv[1], "country": sys.argv[2], "password": sys.argv[3], "turnstile_token": "x"})
print(json.dumps({"status": r.status_code, "must_change_password": r.json().get("must_change_password"), "access": tok, "refresh": r.cookies.get("refresh_token"),
                  "detail": r.json().get("detail")}))
