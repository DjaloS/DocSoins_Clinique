# Iteration 79 UI seed: iter75 seed (completed consult + unpaid COMPLETED appts) + consultation version 2 + TEST-doctor public (no photo).
# `python tests/iter79_ui_seed.py setup|cleanup`
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend/tests")
import iter75_ui_seed as S  # noqa: E402

F = "/tmp/iter79_ui_orig.json"


def setup():
    d = S.db.doctors.find_one({"id": S.DID}, {"_id": 0, "is_test": 1, "schedule": 1})
    json.dump(d, open(F, "w"))
    S.setup()
    st = json.load(open(S.STATE))
    S.db.consultations.update_one({"id": st["consults"][0]}, {"$set": {"version": 2, "modified_at": datetime.now(timezone.utc).isoformat()}})
    S.db.doctors.update_one({"id": S.DID}, {"$unset": {"is_test": ""}})
    print("done", st["done"], "consult", st["consults"][0])


def cleanup():
    S.cleanup()
    o = json.load(open(F))
    if o.get("is_test"):
        S.db.doctors.update_one({"id": S.DID}, {"$set": {"is_test": True}})
    print(S.db.doctors.find_one({"id": S.DID}, {"_id": 0, "is_test": 1}))


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
