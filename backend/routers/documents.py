"""Liste des documents du cabinet : ordonnances, comptes rendus et reçus (titres seulement, jamais le contenu médical)."""
from bson import ObjectId
from fastapi import APIRouter, Depends

from database import db
from auth import require_roles
from cabinet import cabinet_doctor_ids
import report_ai

router = APIRouter(prefix="/api/documents", tags=["documents"])


async def _names(ids: set[str]) -> dict:
    oids = [ObjectId(i) for i in ids if i and ObjectId.is_valid(i)]
    return {str(u["_id"]): u.get("name") for u in await db.users.find({"_id": {"$in": oids}}, {"name": 1}).to_list(len(oids) or 1)}


async def _receipts(doctor_ids: list[str]) -> list[dict]:
    return await db.receipts.find({"doctor_id": {"$in": doctor_ids}}, {"_id": 0}).sort("date", -1).to_list(500)


@router.get("")
async def list_documents(user: dict = Depends(require_roles("doctor", "secretary", "clinic"))):
    ids = await cabinet_doctor_ids(user) or [] if user["role"] != "clinic" else []
    recs = await _receipts(ids)
    reports, rxs = [], []
    if user["role"] in ("doctor", "clinic"):
        uid = str(user["_id"])
        reports = await db.medical_reports.find({"doctor_user_id": uid}, {"_id": 0, "enc": 0, "versions.enc": 0}).sort("created_at", -1).to_list(500)
        rxs = await db.prescriptions.find({"doctor_id": uid, "status": {"$ne": "CANCELLED"}},
                                          {"_id": 0, "id": 1, "code": 1, "patient_id": 1, "patient_name": 1, "version": 1, "created_at": 1, "client_ref": 1,
                                           "clinic_visit_id": 1, "sent": 1}).sort("created_at", -1).to_list(500)
    by_ref, by_rx, by_inv = {}, {}, {}
    if user["role"] == "doctor":
        async for c in db.consultations.find({"doctor_user_id": str(user["_id"]), "status": "DONE"}, {"_id": 0, "client_ref": 1, "appointment_id": 1, "rx_client_refs": 1}):
            by_ref[c.get("client_ref")] = c.get("appointment_id")
            for x in c.get("rx_client_refs") or []:
                by_rx[x] = c.get("appointment_id")
        ids = [r.get("invoice_id") for r in recs if r.get("invoice_id")]
        async for i in db.invoices.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "appointment_id": 1}):
            by_inv[i["id"]] = i.get("appointment_id")
    names = await _names({d.get("patient_id") for d in reports + recs})
    out = []
    for r in reports:
        draft = r.get("status") == "DRAFT"
        last = (r.get("versions") or [{}])[-1]
        ref = (last.get("signature_hash") or "")[:8].upper() if not draft and last.get("signature_hash") else f"CR-{r['id'][:6].upper()}"
        out.append({"id": r["id"], "type": "cr", "title": "Compte rendu" if str(report_ai.LABELS.get(r["kind"], "")).startswith("Compte rendu") else report_ai.LABELS.get(r["kind"], "Document"), "patient_id": r["patient_id"],
                    "patient_name": names.get(r["patient_id"]) or "Patient", "ref": ref, "date": r.get("updated_at") or r.get("created_at"),
                    "version": f"v{r.get('version') or 1}", "state": "draft" if draft else "signed", "appointment_id": by_ref.get(r.get("consult_ref")),
                    "clinic_visit_id": r.get("clinic_visit_id"), "sent": r.get("status") == "SENT"})
    for p in rxs:
        out.append({"id": p["id"], "type": "ord", "title": "Ordonnance", "patient_id": p.get("patient_id"), "patient_name": p.get("patient_name") or "Patient",
                    "ref": p.get("code"), "date": p.get("created_at"), "version": f"v{p.get('version') or 1}", "state": "signed", "appointment_id": by_rx.get(p.get("client_ref")),
                    "sent": bool(p.get("sent")), "clinic_visit_id": p.get("clinic_visit_id")})
    for r in recs:
        out.append({"id": r["id"], "type": "rec", "title": "Reçu de paiement", "patient_id": r.get("patient_id"),
                    "patient_name": names.get(r.get("patient_id")) or "Patient", "ref": r.get("number"), "date": r.get("date"),
                    "version": None, "state": "signed", "receipt": r, "appointment_id": by_inv.get(r.get("invoice_id"))})
    out.sort(key=lambda d: d["date"] or "", reverse=True)
    return {"items": out, "todo": sum(1 for d in out if d["state"] == "draft")}


@router.get("/nav")
async def nav(user: dict = Depends(require_roles("doctor", "secretary"))):
    """Carte du cabinet (menu de gauche) et nombre de brouillons à signer."""
    todo = await db.medical_reports.count_documents({"doctor_user_id": str(user["_id"]), "status": "DRAFT"}) if user["role"] == "doctor" else 0
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0}) if user["role"] == "doctor" else None
    if not d and user.get("clinic_id"):
        d = await db.doctors.find_one({"clinic_id": user["clinic_id"]}, {"_id": 0})
    clinic_id = (d or {}).get("clinic_id") or user.get("clinic_id")
    c = await db.clinics.find_one({"id": clinic_id}, {"_id": 0, "name": 1, "district": 1, "city": 1}) if clinic_id else None
    c = c or {}
    name = c.get("name") or (d or {}).get("clinic_name") or (f"Cabinet {d['name']}" if d and d.get("name") else "Cabinet")
    return {"todo": todo, "cabinet_name": name, "district": c.get("district") or (d or {}).get("district") or "",
            "city": c.get("city") or (d or {}).get("city") or ""}
