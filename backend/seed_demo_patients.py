"""Données de démonstration (aperçu) : patients du médecin de démonstration et rendez-vous, dont deux aujourd'hui. Idempotent."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from database import db
from auth import hash_password

PATIENTS = [("Aissatou Bah", "1992-03-14", "+224622123456"), ("Mamadou Camara", "1974-01-01", "+224655987612"),
            ("Fatoumata Sylla", "2019-06-02", "+224621556677"), ("Ibrahima Keita", "1995-11-20", "+224628440003"),
            ("Kadiatou Diallo", "1997-08-09", "+224664112247"), ("Oumar Soumah", "1972-02-17", "+224621778856")]


async def main():
    doc_user = await db.users.find_one({"email": "dr.diallo@keneya.gn"})
    doctor = await db.doctors.find_one({"user_id": str(doc_user["_id"])})
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    plan = {0: [(-20, "COMPLETED")], 1: [(-5, "COMPLETED"), (3, "CONFIRMED")], 2: [(-40, "COMPLETED")],
            3: [(0, "TODAY1")], 4: [(0, "TODAY2"), (-12, "COMPLETED")], 5: [(-3, "CANCELLED"), (6, "CONFIRMED")]}
    for i, (name, birth, phone) in enumerate(PATIENTS):
        email = f"demo.patient{i + 1}@keneya.gn"
        u = await db.users.find_one({"email": email})
        if not u:
            r = await db.users.insert_one({"email": email, "name": name, "role": "patient", "phone": phone, "birth_date": birth,
                                           "password_hash": hash_password(uuid.uuid4().hex), "is_demo_data": True, "created_at": now.isoformat()})
            uid = str(r.inserted_id)
        else:
            uid = str(u["_id"])
        for off, st in plan[i]:
            if st.startswith("TODAY"):
                h = min(now.hour + (1 if st == "TODAY1" else 2), 22)
                date, start, status = today, f"{h:02d}:00", "CONFIRMED"
            else:
                date, start, status = (now + timedelta(days=off)).strftime("%Y-%m-%d"), "10:30", st
            if await db.appointments.find_one({"patient_id": uid, "doctor_id": doctor["id"], "date": date, "is_demo_data": True}):
                continue
            end = f"{int(start[:2]):02d}:30"
            await db.appointments.insert_one({"id": str(uuid.uuid4()), "doctor_id": doctor["id"], "doctor_user_id": str(doc_user["_id"]), "doctor_name": doctor.get("name"),
                                              "specialty": doctor.get("specialty"), "patient_id": uid, "patient_name": name, "patient_phone": phone,
                                              "date": date, "start_time": start, "end_time": end, "status": status, "type": "SCHEDULED", "mode": "IN_PERSON",
                                              "reason": "Consultation", "fee_gnf": doctor.get("consultation_fee_gnf") or 150000, "payment_status": "UNPAID",
                                              "is_demo_data": True, "created_at": now.isoformat()})
    print("ok", await db.appointments.count_documents({"is_demo_data": True}))
    # Rendez-vous de démonstration rattachés à de vrais créneaux (visibles dans l'agenda).
    for a in await db.appointments.find({"is_demo_data": True, "doctor_id": doctor["id"], "slot_id": {"$exists": False}, "date": {"$gte": today}}).to_list(50):
        q = {"doctor_id": doctor["id"], "date": a["date"], "is_booked": {"$ne": True}}
        if a["date"] == today:
            q["start_time"] = {"$gt": now.strftime("%H:%M")}
        s = await db.slots.find_one(q, sort=[("start_time", 1)])
        if s:
            await db.slots.update_one({"_id": s["_id"]}, {"$set": {"is_booked": True}})
            await db.appointments.update_one({"_id": a["_id"]}, {"$set": {"slot_id": s["id"], "start_time": s["start_time"], "end_time": s.get("end_time", a["end_time"])}})
            print("linked", a["patient_name"], a["date"], s["start_time"])


if __name__ == "__main__":
    asyncio.run(main())
