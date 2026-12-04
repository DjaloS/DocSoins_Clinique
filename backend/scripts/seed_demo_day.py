"""Jeu de démonstration fixe DEMO-ATLA (Clinique Atlantique) pour rejouer minuit, retard et départ à tout moment.
Recrée à chaque lancement 3 patients et 3 visites marqués DEMO-ATLA (rien d'autre n'est modifié) :
  - « Démo Minuit » : visite d'hier terminée, départ non fait (badge « Hier » en tête) ;
  - « Démo Retard » : chez le médecin depuis 1 h 15 (« Retard ») ;
  - « Démo Départ » : consultation terminée aujourd'hui, bouton « Départ » au secrétariat.
Lancement : python3 scripts/seed_demo_day.py"""
import asyncio
import sys
import uuid
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routers.clinic_visits import remove_visit  # noqa: E402

CLINIC = "DEMO-ATLA-CLINIQUE"
TAG = "DEMO-ATLA"
PATIENTS = [("DEMO-ATLA-P1", "Démo Minuit", "M", "1971-03-14"), ("DEMO-ATLA-P2", "Démo Retard", "F", "1994-06-02"), ("DEMO-ATLA-P3", "Démo Départ", "F", "1987-11-20")]


async def ds_code() -> str:
    c = await db.counters.find_one_and_update({"_id": "ds_code"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"DS-{c['seq']:04d}"


async def patient(key: str, name: str, sex: str, birth: str) -> dict:
    # Marqueur DEMO-ATLA en base seulement (demo_key) ; à l'écran, un numéro de dossier normal.
    u = await db.users.find_one({"demo_tag": TAG, "$or": [{"demo_key": key}, {"ds_code": key}]})
    if not u:
        await db.users.insert_one({"role": "patient", "name": name, "sex": sex, "demo_key": key, "demo_tag": TAG, "email": f"{key.lower()}@demo.docsoins.invalid",
                                   "status": "ACTIVE", "created_at": datetime.now(timezone.utc).isoformat()})
        u = await db.users.find_one({"demo_key": key, "demo_tag": TAG})
    fix = {"demo_key": key, "birth_date": birth}
    if not str(u.get("ds_code") or "").startswith("DS-"):
        fix["ds_code"] = await ds_code()
    await db.users.update_one({"_id": u["_id"]}, {"$set": fix})
    return await db.users.find_one({"_id": u["_id"]})


def visit(u: dict, doc: dict, day: datetime, n: int, status: str, arrived: datetime, hist: list[tuple[str, datetime]], **extra) -> dict:
    return {"id": str(uuid.uuid4()), "clinic_id": CLINIC, "patient_id": str(u["_id"]), "patient_name": u["name"], "ds_code": u["ds_code"],
            "date": day.strftime("%Y-%m-%d"), "time": arrived.strftime("%H:%M"), "doctor_user_id": doc["user_id"], "doctor_name": doc["name"],
            "status": status, "active": status not in ("termine", "parti", "parti_avant_la_fin"), "kind": "sans_rdv", "demo_tag": TAG,
            "motif": "Consultation de démonstration", "tracking_number": f"{day.strftime('%y%m%d')}-9{n:02d}", "arrived_at": arrived.isoformat(),
            "history": [{"status": s, "at": t.isoformat(), "by_name": "Démo"} for s, t in hist], "created_at": arrived.isoformat(), **extra}


async def main() -> None:
    doc = await db.clinic_members.find_one({"clinic_id": CLINIC, "roles": "medecin", "status": "ACTIVE", "email": "barry.medecin@atlantique.gn"}, {"user_id": 1, "name": 1}) \
        or await db.clinic_members.find_one({"clinic_id": CLINIC, "roles": "medecin", "status": "ACTIVE"}, {"user_id": 1, "name": 1}, sort=[("created_at", 1)])
    if not doc:
        raise SystemExit("Aucun médecin actif dans la clinique de démonstration.")
    async for v in db.clinic_visits.find({"clinic_id": CLINIC, "demo_tag": TAG}, {"id": 1}):
        await remove_visit(v["id"])
    now = datetime.now(timezone.utc)  # Conakry = UTC+0
    yday = now - timedelta(days=1)
    p1, p2, p3 = [await patient(*x) for x in PATIENTS]
    t1 = yday.replace(hour=22, minute=40, second=0, microsecond=0)
    t2 = now - timedelta(minutes=75)
    t3 = now - timedelta(minutes=50)
    rows = [
        visit(p1, doc, yday, 1, "termine", t1, [("arrive", t1), ("en_consultation", t1 + timedelta(minutes=20)), ("termine", t1 + timedelta(minutes=55))]),
        visit(p2, doc, now, 2, "prepare", t2, [("arrive", t2), ("prepare", t2)], direct_to_doctor=True, direct_at=t2.isoformat()),
        visit(p3, doc, now, 3, "termine", t3, [("arrive", t3), ("en_consultation", t3 + timedelta(minutes=10)), ("termine", t3 + timedelta(minutes=30))]),
    ]
    await db.clinic_visits.insert_many(rows)
    for r in rows:
        print(r["tracking_number"], r["patient_name"], r["date"], r["status"])


asyncio.run(main())
