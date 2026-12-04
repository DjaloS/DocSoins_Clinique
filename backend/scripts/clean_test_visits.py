"""Nettoyage des visites de test : seules les visites TEST_ sans document (ordonnance ou compte rendu, même brouillon) sont supprimées, les autres archivées.
Les patients (dont DS-0046 et DS-0051) et les données DEMO-ATLA ne sont jamais supprimés. Lancement : python3 scripts/clean_test_visits.py [--dry]"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routers.clinic_visits import remove_visit  # noqa: E402


async def main(dry: bool) -> None:
    q = {"$or": [{"motif": {"$regex": "^TEST_"}}, {"patient_name": {"$regex": "^TEST_"}}], "demo_tag": {"$ne": "DEMO-ATLA"}}
    async for v in db.clinic_visits.find(q, {"_id": 0, "id": 1, "tracking_number": 1, "motif": 1}):
        print(v.get("tracking_number"), v.get("motif"), "(simulation)" if dry else await remove_visit(v["id"]))


asyncio.run(main("--dry" in sys.argv))
