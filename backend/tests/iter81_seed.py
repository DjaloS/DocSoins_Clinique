# Iteration 81 seed: iter79 UI seed + link the 08:30 report to its consultation (consult_ref == consultation.client_ref, as ReportSection does in the real flow).
# `python tests/iter81_seed.py setup|cleanup`
import json
import sys

sys.path.insert(0, "/app/backend/tests")
import iter79_ui_seed as S79  # noqa: E402
import iter75_ui_seed as S  # noqa: E402


def setup():
    S79.setup()
    st = json.load(open(S.STATE))
    c = S.db.consultations.find_one({"id": st["consults"][0]}, {"client_ref": 1})
    S.db.medical_reports.update_one({"id": st["reports"][0]}, {"$set": {"consult_ref": c["client_ref"]}})
    print("linked report", st["reports"][0], "->", c["client_ref"])


def cleanup():
    S79.cleanup()


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
