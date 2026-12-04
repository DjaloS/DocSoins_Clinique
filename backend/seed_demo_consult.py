"""Aperçu uniquement : consultation terminée complète pour Aissatou Bah et arrivées réalistes du jour. Idempotent."""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

from database import db
from security import encrypt_json
from care import assert_care
from routers.records import RecordIn, ClinicalNoteIn, save_record, push_note, dec_fields
from routers.prescriptions import create_prescription, PrescriptionIn
from routers.reports import create_draft, validate, send, DraftIn
from routers.billing import pay_cash, CashIn

FEE = 30000


async def _drug(dci_re: str, form_re: str) -> dict:
    d = await db.drug_catalog.find_one({"dci": {"$regex": dci_re, "$options": "i"}, "form": {"$regex": form_re, "$options": "i"}, "box_size": {"$ne": None}}, {"_id": 0})
    return {"name": f"{d.get('brand') or d['dci']} {d.get('strength') or ''}".strip(), "drug_id": d["id"], "dci": d["dci"], "form": d["form"],
            "strength": d.get("strength") or "", "presentation": d.get("presentation") or "", "box_size": d.get("box_size")} if d else {}


async def seed_templates(uid: str):
    """Modèles d'ordonnance du médecin de démonstration (dont un avec de l'amoxicilline)."""
    if await db.rx_templates.find_one({"doctor_id": uid, "is_demo_data": True}):
        return
    para = await _drug("^parac[ée]tamol$", "comprim")
    amox = await _drug("^amoxicilline( trihydrat[ée]e)?$", "g[ée]lule")
    aml = await _drug("amlodipine", "comprim")
    line = lambda d, i, days, meal="": {**d, "unit": "comprimé" if "comprim" in d.get("form", "") else "gélule", "intakes": dict(zip(("morning", "noon", "evening", "bedtime"), i)),
                                        "meal": meal, "duration_days": days}
    tpls = [("Fièvre de l'adulte", [line(para, (1, 1, 1, 0), 3)]), ("Renouvellement tension", [line(aml, (1, 0, 0, 0), 30)]),
            ("Angine de l'adulte", [line(amox, (1, 0, 1, 0), 7, "pendant"), line(para, (1, 1, 1, 0), 3)])]
    for name, items in tpls:
        items = [i for i in items if i.get("name")]
        if items:
            await db.rx_templates.insert_one({"id": str(uuid.uuid4()), "doctor_id": uid, "name": name, "items": items, "notes": "",
                                              "created_at": datetime.now(timezone.utc).isoformat(), "is_demo_data": True})


async def seed_allergies(user: dict):
    """Allergies renseignées pour tous les patients de démonstration."""
    plan = {"demo.patient3@keneya.gn": ["Aspirine"], "demo.patient5@keneya.gn": ["Sulfamides"]}
    async for u in db.users.find({"role": "patient", "email": {"$regex": "^demo\\.patient"}}):
        pid = str(u["_id"])
        existing = await db.patient_records.find_one({"patient_id": pid})
        prev = dec_fields((existing or {}).get("fields"))
        if prev.get("allergies") or prev.get("no_known_allergy"):
            continue
        try:
            acc = await assert_care(user, pid, log=False)
        except Exception:
            continue
        al = plan.get(u["email"], [])
        await save_record(RecordIn(patient_id=pid, allergies=al, no_known_allergy=not al, antecedents=prev.get("antecedents") or "", treatments=prev.get("treatments") or "",
                                   blood_type=prev.get("blood_type"), vitals=prev.get("vitals") or {}, pregnant=bool(prev.get("pregnant")), due_date=prev.get("due_date"),
                                   breastfeeding=bool(prev.get("breastfeeding"))), acc, user, history=False)
        print("allergies", u["name"], al or "aucune connue")


async def main():
    if os.environ.get("DEMO_MODE", "false").lower() != "true":
        print("DEMO_MODE inactif : rien à faire")
        return
    user = await db.users.find_one({"email": "dr.diallo@keneya.gn"})
    doctor = await db.doctors.find_one({"user_id": str(user["_id"])})
    patient = await db.users.find_one({"email": "demo.patient1@keneya.gn"})
    pid = str(patient["_id"])
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    await db.doctors.update_one({"_id": doctor["_id"]}, {"$set": {"consultation_fee_gnf": FEE}})
    if not doctor.get("schedule"):
        week = {str(i): [["08:30", "12:30"], ["14:00", "17:00"]] for i in range(5)}
        await db.doctors.update_one({"_id": doctor["_id"]}, {"$set": {"schedule": {"duration": 30, "days": {**week, "5": [["09:00", "12:00"]]}, "closed_dates": []}}})
    await db.appointments.update_many({"doctor_id": doctor["id"], "date": {"$gte": today}, "payment_status": {"$ne": "PAID"}}, {"$set": {"fee_gnf": FEE}})
    # Arrivées réalistes : 5 à 15 minutes avant l'heure du rendez-vous.
    async for a in db.appointments.find({"doctor_id": doctor["id"], "date": today, "status": "ARRIVED"}):
        h, m = map(int, a["start_time"].split(":"))
        at = datetime(now.year, now.month, now.day, h, m, tzinfo=timezone.utc) - timedelta(minutes=8 + (m % 7))
        await db.appointments.update_one({"_id": a["_id"]}, {"$set": {"arrived_at": at.isoformat()}})
    appt = await db.appointments.find_one({"doctor_id": doctor["id"], "patient_id": pid, "date": today, "status": "COMPLETED"})
    await seed_templates(str(user["_id"]))
    await seed_allergies(user)
    if not appt or await db.consultations.find_one({"appointment_id": appt["id"], "is_demo_data": True, "status": "DONE"}):
        print("déjà prête")
        return
    await db.consultations.update_many({"appointment_id": appt["id"], "status": "DONE"}, {"$set": {"status": "REPLACED_DEMO"}})
    h, m = map(int, appt["start_time"].split(":"))
    start = datetime(now.year, now.month, now.day, h, m, tzinfo=timezone.utc) + timedelta(minutes=2)
    end = start + timedelta(minutes=21)
    acc = await assert_care(user, pid, log=False)
    vitals = {"tension": "12/8", "pouls": "84", "temperature": "38,6", "poids": "62", "taille": "165", "spo2": "98", "glycemie": "0,95"}
    await save_record(RecordIn(patient_id=pid, allergies=["Pénicilline"], antecedents="Paludisme en 2025", treatments="Aucun",
                               blood_type="O+", vitals=vitals), acc, user)
    ref = f"demo-{uuid.uuid4().hex[:20]}"
    motif, dx = "Fièvre et maux de tête depuis 2 jours, frissons le soir.", "Paludisme simple (TDR positif)"
    await push_note(ClinicalNoteIn(patient_id=pid, motif=motif, note="TDR paludisme positif. Pas de signe de gravité.", diagnosis=dx, client_ref=ref), user, acc)
    had_sig = bool(doctor.get("signature_png"))
    if not had_sig:
        await db.doctors.update_one({"_id": doctor["_id"]}, {"$set": {"signature_png": "data:image/png;base64,iVBORw0KGgo="}})
    rx_ref = f"demo-rx-{uuid.uuid4().hex[:16]}"
    try:
        rx = await create_prescription(PrescriptionIn(patient_id=pid, patient_name=patient["name"], appointment_id=appt["id"], client_ref=rx_ref, items=[
            {"name": "Artéméther + luméfantrine 20 mg/120 mg", "dci": "artéméther + luméfantrine", "unit": "comprimé", "intakes": {"morning": 4, "evening": 4},
             "meal": "pendant", "duration_days": 3, "quantity": 24, "box_size": 24, "boxes": 1},
            {"name": "Paracétamol 1 g", "dci": "paracétamol", "unit": "comprimé", "intakes": {"morning": 1, "noon": 1, "evening": 1},
             "meal": "", "duration_days": 3, "quantity": 9, "box_size": 8, "boxes": 2}]), user)
    finally:
        if not had_sig:
            await db.doctors.update_one({"_id": doctor["_id"]}, {"$unset": {"signature_png": ""}})
    rep = await create_draft(DraftIn(patient_id=pid, kind="compte_rendu", use_ai=False, motif=motif, diagnosis=dx, rx_client_refs=[rx_ref],
                                     next_appointment="Contrôle dans 7 jours si la fièvre persiste", consult_ref=ref), user)
    await validate(rep["id"], user)
    await send(rep["id"], user)
    await pay_cash(CashIn(doctor_id=doctor["id"], amount_gnf=FEE, amount_received_gnf=50000, patient_name=patient["name"], patient_id=pid,
                          appointment_id=appt["id"], client_ref=f"demo-cash-{uuid.uuid4().hex[:12]}"), user)
    for col, q in ((db.prescriptions, {"client_ref": rx_ref}), (db.medical_reports, {"id": rep["id"]})):
        await col.update_one(q, {"$set": {"created_at": start.isoformat(), "is_demo_data": True}})
    await db.consultations.insert_one({"id": str(uuid.uuid4()), "client_ref": ref, "doctor_user_id": str(user["_id"]), "doctor_name": user.get("name"),
                                       "patient_id": pid, "appointment_id": appt["id"], "prescriptions": [{"code": rx["code"], "status": "sent"}],
                                       "rx_client_refs": [rx_ref], "enc_vitals": encrypt_json(vitals), "version": 1, "status": "DONE",
                                       "started_at": start.isoformat(), "finished_at": end.isoformat(), "is_demo_data": True})
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"completed_at": end.isoformat()}})
    print("consultation de démonstration créée", rx["code"])


if __name__ == "__main__":
    asyncio.run(main())
