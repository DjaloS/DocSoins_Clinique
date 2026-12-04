"""Données fictives pour les captures. `python seed.py` crée, `python seed.py clean` supprime tout ce qui a été créé."""
import asyncio, base64, io, json, sys
from datetime import datetime, timezone
from PIL import Image, ImageDraw, ImageFont
from lib import ROOT, API, db, ctx, async_playwright

STATE = f"{ROOT}/seed_state.json"
PATIENTS = [("Fatoumata", "Camara", "1988-04-12", "+224 620 99 10 01", "F"), ("Mamadou", "Bah", "1975-09-03", "+224 620 99 10 02", "M"),
            ("Aïssatou", "Sow", "1995-01-22", "+224 620 99 10 03", "F"), ("Ibrahima", "Keita", "1969-06-30", "+224 620 99 10 04", "M"),
            ("Kadiatou", "Barry", "2001-11-15", "+224 620 99 10 05", "F")]


def signature() -> str:
    im = Image.new("RGBA", (420, 140), (255, 255, 255, 0)); d = ImageDraw.Draw(im)
    d.text((20, 30), "M. Diallo", font=ImageFont.truetype(f"{ROOT}/fonts/Poppins-Medium.ttf", 46), fill=(11, 58, 92, 255))
    d.line([(20, 105), (300, 95)], fill=(11, 58, 92, 255), width=3)
    buf = io.BytesIO(); im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


async def seed():
    st = {"start": datetime.now(timezone.utc).isoformat()}
    json.dump(st, open(STATE, "w"))
    db.doctors.update_one({"is_demo": True}, {"$set": {"signature_png": signature(), "onmg_number": "ONMG-0000-FICTIF"}})
    async with async_playwright() as p:
        b, c, page = await ctx(p, "secretary")
        r = c.request
        did = (await (await r.get(API + "/clinics/mine")).json())["doctors"][0]["id"]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        free = list(db.slots.find({"doctor_id": did, "is_booked": False}, {"_id": 0}).sort([("date", 1), ("start_time", 1)]))
        tpl = dict(free[0])
        import uuid
        for hh in ("16:00", "16:30", "17:00", "17:30"):
            h, m = hh.split(":"); end = f"{h}:{int(m) + 25:02d}"
            db.slots.insert_one({**tpl, "id": str(uuid.uuid4()), "date": today, "start_time": hh, "end_time": end, "is_booked": False, "is_fixture": True})
        free = list(db.slots.find({"doctor_id": did, "is_booked": False}, {"_id": 0}).sort([("date", 1), ("start_time", 1)]))
        pick = [s for s in free if s["date"] == today and s["start_time"] >= datetime.now(timezone.utc).strftime("%H:%M")][:4] + [s for s in free if s["date"] > today][:1]
        ids, appts = [], []
        for fn, ln, bd, ph, sx in PATIENTS:
            res = await r.post(API + "/patients", data={"first_name": fn, "last_name": ln, "birth_date": bd, "phone": ph, "sex": sx})
            ids.append((await res.json())["id"])
        for pid, s in zip(ids, pick):
            res = await r.post(API + "/appointments/staff-book", data={"slot_id": s["id"], "patient_id": pid, "mode": "IN_PERSON", "reason": "Consultation"})
            appts.append((await res.json())["id"])
        for a in appts[:2]:
            await r.patch(f"{API}/appointments/{a}/status", data={"status": "ARRIVED"})
        await r.post(API + "/messages", data={"conv_id": "cabinet", "text": "Bonjour Docteur, Mme Camara est arrivée en salle d'attente."})
        await b.close()
    for pid in ids[:3]:
        db.record_shares.insert_one({"patient_id": pid, "doctor_id": did, "active": True, "basis": "code", "created_at": st["start"]})
    st.update({"patients": ids, "appts": appts, "doctor": did, "slots": [s["id"] for s in pick]})
    json.dump(st, open(STATE, "w"))
    print("seeded", len(ids), len(appts), "today slots:", len(pick))


def clean():
    from bson import ObjectId
    st = json.load(open(STATE))
    q = {"$or": [{"created_at": {"$gte": st["start"]}}, {"patient_id": {"$in": st.get("patients", [])}}, {"at": {"$gte": st["start"]}}]}
    for c in db.list_collection_names():
        if c not in ("users", "doctors", "slots", "drug_catalog", "settings", "specialties"):
            n = db[c].delete_many(q).deleted_count
            if n:
                print(c, n)
    print("users", db.users.delete_many({"_id": {"$in": [ObjectId(i) for i in st.get("patients", [])]}, "role": "patient"}).deleted_count)
    db.users.delete_many({"email": {"$regex": "^fictif\\."}})
    db.doctors.delete_many({"is_fixture": True})
    db.slots.delete_many({"is_fixture": True})
    db.slots.update_many({"id": {"$in": st.get("slots", [])}}, {"$set": {"is_booked": False}})
    db.doctors.update_one({"is_demo": True}, {"$unset": {"signature_png": "", "onmg_number": ""}})
    print("clean ok")


if __name__ == "__main__":
    clean() if sys.argv[1:] == ["clean"] else asyncio.run(seed())
