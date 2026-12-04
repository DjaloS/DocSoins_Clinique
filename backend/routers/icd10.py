"""Référentiel CIM-10 importé par l'admin (CSV officiel) et recherche pour le diagnostic."""
import csv
import io
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pymongo import UpdateOne

from database import db
from auth import require_roles

router = APIRouter(prefix="/api/icd10", tags=["icd10"])
TEMPLATE = "code;libelle\nA00;Choléra\nB50;Paludisme à Plasmodium falciparum\n"
MAX_BYTES = 5 * 1024 * 1024


@router.get("/template.csv")
async def template():
    return Response(TEMPLATE.encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=modele_cim10_guidoc.csv"})


@router.get("/meta")
async def meta(user: dict = Depends(require_roles("doctor", "admin"))):
    return {"count": await db.icd10.count_documents({})}


@router.get("/search")
async def search(q: str = "", user: dict = Depends(require_roles("doctor"))):
    q = q.strip()
    if len(q) < 2:
        return {"items": []}
    rx = re.escape(q)
    items = await db.icd10.find({"$or": [{"code": {"$regex": f"^{rx}", "$options": "i"}},
                                         {"label": {"$regex": rx, "$options": "i"}}]},
                                {"_id": 0, "code": 1, "label": 1}).sort("code", 1).to_list(15)
    return {"items": items}


@router.post("/import")
async def import_csv(file: UploadFile = File(...), user: dict = Depends(require_roles("admin"))):
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Fichier trop volumineux (5 Mo maximum)")
    text = raw.decode("utf-8-sig", errors="replace")
    head = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if head.count(";") >= head.count(",") else ",")
    cols = [(c or "").strip().lower() for c in (reader.fieldnames or [])]
    if "code" not in cols or "libelle" not in cols:
        raise HTTPException(400, "Colonnes attendues : code ; libelle")
    ops, errors = [], 0
    for row in reader:
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not r.get("code") or not r.get("libelle"):
            errors += 1
            continue
        ops.append(UpdateOne({"code": r["code"].upper()}, {"$set": {"code": r["code"].upper(), "label": r["libelle"]}}, upsert=True))
    if ops:
        await db.icd10.bulk_write(ops, ordered=False)
    await db.icd10.create_index("code")
    await db.drug_catalog_meta.update_one({"_id": "icd10"}, {"$set": {"updated_at": datetime.now(timezone.utc).isoformat(),
                                                                      "by": user.get("email")}}, upsert=True)
    return {"imported": len(ops), "error_count": errors, "count": await db.icd10.count_documents({})}


@router.delete("")
async def clear(user: dict = Depends(require_roles("admin"))):
    await db.icd10.delete_many({})
    return {"count": 0}
