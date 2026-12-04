"""Cabinets / structures de santé (table clinics)."""
from fastapi import APIRouter, Depends

from database import db
from auth import require_roles
from cabinet import cabinet_doctor_ids

router = APIRouter(prefix="/api/clinics", tags=["clinics"])


def clinic_address(c: dict | None) -> str:
    if not c:
        return ""
    parts = [c.get("quartier"), c.get("commune"), c.get("ville") or "Conakry", "Guinée"]
    return ", ".join(p for p in parts if p)


@router.get("/mine")
async def my_clinic(user: dict = Depends(require_roles("doctor", "secretary", "admin"))):
    ids = await cabinet_doctor_ids(user)
    q = {} if ids is None else {"id": {"$in": ids}}
    doctors = await db.doctors.find(q, {"_id": 0, "id": 1, "name": 1, "specialty": 1, "consultation_fee_gnf": 1,
                                        "district": 1, "clinic_id": 1, "is_demo": 1}).to_list(200)
    clinic_id = user.get("clinic_id") or (doctors[0].get("clinic_id") if user["role"] == "doctor" and doctors else None)
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0}) if clinic_id else None
    return {"clinic": clinic, "doctors": doctors}
