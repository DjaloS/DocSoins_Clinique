# Iteration 121 cleanup: delete only the records created by this run (id diff vs snapshot), restore the 2 appointments used.
import asyncio, os, sys, json
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient

APPLY = "--apply" in sys.argv
BEFORE = json.load(open("/tmp/i121_before.json"))
REFS = ["399e4792-9c6a-4885-8f5e-d9e759036f70", "3056a761-7a2e-431c-aa24-50e757ff8b6b"]
PIDS = ["6afc652e5dcba12b580d19f6", "6afc652e5dcba12b580d19fb"]
APPTS = ["DEMO_L2_9bd6630975904d8eb50ef84e797bac57", "DEMO_L2_a1d5152c12394075a78fd1f0ef101835"]


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for c, old in BEFORE["ids"].items():
        new = [d async for d in db[c].find({"id": {"$nin": old}}, {"_id": 0})]
        print(f"== {c}: {len(new)} new")
        for d in new:
            print("  ", json.dumps({k: d.get(k) for k in ("id", "patient_id", "appointment_id", "amount_gnf", "method", "date", "total_cash", "count", "type", "kind", "user_id", "client_ref", "status")}, default=str))
        if APPLY and new and (c != "daily_cash_journals" or all(d.get("date") == "2026-11-25" and d.get("total_cash") == 60000 for d in new)):
            r = await db[c].delete_many({"id": {"$in": [d["id"] for d in new]}})
            print("   deleted", r.deleted_count)
    RX = "28e2b1c3-9c91-421e-bacd-dd3c4000c7f1"
    for c in ("prescription_events", "rx_share_links"):
        docs = [d async for d in db[c].find({"prescription_id": RX}, {"_id": 1, "token": 1, "type": 1})]
        print(f"== {c} for rx {RX}: {len(docs)}", [str(d["_id"]) for d in docs])
        if APPLY and docs:
            print("   deleted", (await db[c].delete_many({"prescription_id": RX})).deleted_count)
    j = await db.daily_cash_journals.find_one({"id": "dfbe4a5f-8760-42f6-8e12-542a9dc76c6f"}, {"_id": 0})
    print("journal dfbe", j.get("total_cash"), j.get("count"))
    for pid in PIDS:
        rec = await db.patient_records.find_one({"patient_id": pid}, {"clinical_notes.client_ref": 1, "vitals_history": 1})
        print("record", pid, [n.get("client_ref") for n in (rec or {}).get("clinical_notes", [])], len((rec or {}).get("vitals_history") or []))
        if APPLY:
            await db.patient_records.update_one({"patient_id": pid}, {"$pull": {"clinical_notes": {"client_ref": {"$in": REFS}}}})
    print("drafts", await db.consult_drafts.count_documents({"patient_id": {"$in": PIDS}}))
    for a in APPTS:
        orig = BEFORE[a]
        print("appt", a, await db.appointments.find_one({"id": a}, {"_id": 0, "status": 1, "payment_status": 1, "completed_at": 1, "started_at": 1, "invoice_id": 1}))
        if APPLY:
            await db.appointments.update_one({"id": a}, {"$set": {"status": orig["status"], "payment_status": "UNPAID", "invoice_id": orig.get("invoice_id")},
                                                         "$unset": {"completed_at": "", "started_at": "", "paid_at": ""}})


asyncio.run(main())
