"""Référentiel médicaments importé par l'admin (CSV), favoris, modèles d'ordonnance et dictée vocale."""
import csv
import io
import os
import re
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pymongo import UpdateOne

from database import db
from auth import require_roles
from ai_control import ai_guard, record_use
from drug_families import family_of, families_out

load_dotenv()
router = APIRouter(prefix="/api/drugs", tags=["drugs"])

COLUMNS = ["dci", "nom_commercial", "forme", "dosage", "voie", "presentation", "boite", "dose_ref_mg_kg_jour", "source"]
TEMPLATE = (
    "dci;nom_commercial;forme;dosage;voie;presentation;boite;dose_ref_mg_kg_jour;source\n"
    "paracétamol;;comprimé;500 mg;orale;boîte de 16 comprimés;16;;OMS Liste modèle des médicaments essentiels 2023\n"
    "amoxicilline;;gélule;500 mg;orale;boîte de 12 gélules;12;;OMS Liste modèle des médicaments essentiels 2023\n"
)
MAX_IMPORT_BYTES = 5 * 1024 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _key(r: dict) -> str:
    return "|".join((r.get(k) or "").strip().lower() for k in ("dci", "brand", "form", "strength"))


async def _meta() -> dict:
    m = await db.drug_catalog_meta.find_one({"_id": "catalog"}, {"_id": 0}) or {}
    return {"version": (m.get("updated_at") or "") + "-f1", "count": await db.drug_catalog.count_documents({}),
            "interactions_configured": await db.drug_interactions.count_documents({}) > 0}


@router.get("/catalog/meta")
async def catalog_meta(user: dict = Depends(require_roles("doctor", "admin"))):
    return await _meta()


@router.get("/catalog")
async def catalog(user: dict = Depends(require_roles("doctor", "admin"))):
    items = await db.drug_catalog.find({}, {"_id": 0, "key": 0}).sort("dci", 1).to_list(20000)
    for d in items:
        d["family"] = family_of(d.get("dci", ""))
    return {**await _meta(), "items": items}


@router.get("/families")
async def families(user: dict = Depends(require_roles("doctor", "admin"))):
    return {"items": families_out()}


@router.get("/template.csv")
async def template():
    return Response(TEMPLATE.encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=modele_medicaments_guidoc.csv"})


BOX_RE = re.compile(r"(\d+)\s*(?:comprim|gélule|gelule|sachet|capsule|ampoule|suppositoire|ovule|pastille|lyophilisat)", re.I)
STRENGTH_RE = re.compile(r"\d+(?:\s\d{3})*(?:[.,]\d+)?\s*(?:mg|g|µg|microgrammes?|ml|UI|unités|MU|U|%)(?:\s*/\s*\d*(?:[.,]\d+)?\s*(?:ml|g|dose))?(?![a-zé])", re.I)


def box_size(text: str) -> int | None:
    m = BOX_RE.search(text or "")
    return int(m.group(1)) if m else None


def _parse_bdpm(text: str, cip: str, compo: str = "", gener: str = "") -> list[dict]:
    """BDPM : CIS_bdpm.txt + CIS_CIP_bdpm (présentations), CIS_COMPO_bdpm (substances), CIS_GENER_bdpm (génériques), facultatifs."""
    pres: dict[str, str] = {}
    for line in cip.splitlines():
        c = line.split("\t")
        if len(c) > 2:
            p = c[2].strip()
            cur = pres.get(c[0])
            n, m = box_size(p), box_size(cur or "")
            # Boîte « ville » la plus grande (≤ 30 unités) plutôt qu'un conditionnement hospitalier.
            if cur is None or (n and n <= 30 and (not m or m > 30 or n > m)):
                pres[c[0]] = p
    subs: dict[str, list[str]] = {}
    for line in compo.splitlines():
        c = line.split("\t")
        if len(c) > 6 and c[6].strip() == "SA" and c[3].strip().lower() not in subs.setdefault(c[0], []):
            subs[c[0]].append(c[3].strip().lower())
    gen: dict[str, tuple[str, str]] = {}
    for line in gener.splitlines():
        c = line.split("\t")
        if len(c) > 3:
            gen[c[2].strip()] = (c[1].strip(), "princeps" if c[3].strip() == "0" else "générique")
    rows = []
    for line in text.splitlines():
        c = line.split("\t")
        if len(c) < 7 or "non commercialisée" in c[6].lower():
            continue
        # Virgule suivie d'un espace = fin du nom ; virgule décimale (« 0,5 % ») conservée.
        name = re.split(r",\s", c[1])[0].strip().replace(" POUR CENT", " %")
        sm = STRENGTH_RE.search(name)
        p = pres.get(c[0], "")
        g = gen.get(c[0])
        rows.append({"dci": " + ".join(subs.get(c[0], [])[:3]) or name.split(" ")[0].lower(), "brand": name[:sm.start()].strip().title() if sm else name.title(),
                     "form": c[2].strip(), "strength": sm.group(0) if sm else "", "route": c[3].split(";")[0].strip(),
                     "presentation": p, "box_size": box_size(p), "ref_mg_kg_day": None, "source": "BDPM (ANSM)", "cis": c[0],
                     "generic_group": g[0] if g else "", "generic_type": g[1] if g else ""})
    return rows


def _dec(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def _parse(raw: bytes, cip: bytes = b"", compo: bytes = b"", gener: bytes = b"") -> tuple[list[dict], list[dict]]:
    if raw[:20].split(b"\t")[0].strip().isdigit():
        return _parse_bdpm(_dec(raw), _dec(cip), _dec(compo), _dec(gener)), []
    text = raw.decode("utf-8-sig", errors="replace")
    delim = ";" if text.split("\n", 1)[0].count(";") >= text.split("\n", 1)[0].count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    cols = [c.strip().lower() for c in (reader.fieldnames or [])]
    if "dci" not in cols:
        raise HTTPException(400, f"Colonne « dci » obligatoire. Colonnes attendues : {', '.join(COLUMNS)}")
    rows, errors = [], []
    for n, row in enumerate(reader, start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not r.get("dci"):
            errors.append({"line": n, "error": "DCI manquante"})
            continue
        ref = r.get("dose_ref_mg_kg_jour", "").replace(",", ".")
        try:
            ref_val = float(ref) if ref else None
        except ValueError:
            errors.append({"line": n, "error": "dose_ref_mg_kg_jour doit être un nombre"})
            continue
        rows.append({"dci": r["dci"], "brand": r.get("nom_commercial", ""), "form": r.get("forme", ""),
                     "strength": r.get("dosage", ""), "route": r.get("voie", ""), "presentation": r.get("presentation", ""),
                     "box_size": int(r["boite"]) if r.get("boite", "").isdigit() else box_size(r.get("presentation", "")),
                     "ref_mg_kg_day": ref_val, "source": r.get("source", "")})
    return rows, errors


async def _empty() -> bytes:
    return b""


@router.post("/import")
async def import_csv(file: UploadFile = File(...), mode: str = Form("append"), presentations: UploadFile | None = File(None),
                     compositions: UploadFile | None = File(None), generiques: UploadFile | None = File(None),
                     user: dict = Depends(require_roles("admin"))):
    if mode not in ("append", "replace"):
        raise HTTPException(400, "Mode d'import invalide")
    raw = await file.read(MAX_IMPORT_BYTES * 4 + 1)
    if len(raw) > MAX_IMPORT_BYTES * 4:
        raise HTTPException(413, "Fichier trop volumineux (20 Mo maximum)")
    rd = lambda f: f.read() if f else _empty()  # noqa: E731
    rows, errors = _parse(raw, await rd(presentations), await rd(compositions), await rd(generiques))
    if mode == "replace" and not rows:
        raise HTTPException(400, "Aucune ligne valide : la base actuelle est conservée")
    now = _now()
    ops = []
    for r in rows:
        r["key"] = _key(r)
        ops.append(UpdateOne({"key": r["key"]}, {"$set": {**r, "updated_at": now}, "$setOnInsert": {"id": str(uuid.uuid4())}}, upsert=True))
    added = updated = 0
    if ops:
        res = await db.drug_catalog.bulk_write(ops, ordered=False)
        added, updated = res.upserted_count, res.matched_count
    if mode == "replace":
        # Les identifiants des médicaments conservés ne changent pas (favoris et modèles restent valides).
        await db.drug_catalog.delete_many({"key": {"$nin": [r["key"] for r in rows]}})
    await db.drug_catalog_meta.update_one({"_id": "catalog"}, {"$set": {"updated_at": _now(), "last_file": file.filename,
                                                                        "by": user.get("email")}}, upsert=True)
    return {"added": added, "updated": updated, "errors": errors[:50], "error_count": len(errors), "imported": len(rows),
            "with_presentation": sum(1 for r in rows if r.get("presentation")), "with_box_size": sum(1 for r in rows if r.get("box_size")), **await _meta()}


@router.delete("/catalog")
async def clear_catalog(user: dict = Depends(require_roles("admin"))):
    res = await db.drug_catalog.delete_many({})
    await db.drug_catalog_meta.update_one({"_id": "catalog"}, {"$set": {"updated_at": _now()}}, upsert=True)
    return {"deleted": res.deleted_count}


class FavoritesIn(BaseModel):
    keys: list[str] = Field(default_factory=list, max_length=60)


@router.get("/top")
async def top_drugs(user: dict = Depends(require_roles("doctor"))):
    """Les 8 médicaments les plus prescrits par ce médecin (dernière posologie utilisée)."""
    from security import decrypt_json
    counts, last = {}, {}
    async for d in db.prescriptions.find({"doctor_id": str(user["_id"])}, {"_id": 0, "encrypted_items": 1}).sort("created_at", -1).limit(300):
        for it in decrypt_json(d.get("encrypted_items")) or []:
            n = (it.get("name") or "").strip()
            if n:
                counts[n] = counts.get(n, 0) + 1
                last.setdefault(n, it)
    return {"items": [last[n] for n in sorted(counts, key=lambda k: -counts[k])[:8]]}


@router.get("/favorites")
async def get_favorites(user: dict = Depends(require_roles("doctor"))):
    doc = await db.rx_favorites.find_one({"doctor_id": str(user["_id"])}, {"_id": 0})
    return {"keys": (doc or {}).get("keys", [])}


@router.put("/favorites")
async def set_favorites(body: FavoritesIn, user: dict = Depends(require_roles("doctor"))):
    keys = list(dict.fromkeys(k.strip()[:200] for k in body.keys if k.strip()))
    await db.rx_favorites.update_one({"doctor_id": str(user["_id"])}, {"$set": {"keys": keys}}, upsert=True)
    return {"keys": keys}


class TemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    items: list[dict] = Field(min_length=1, max_length=30)
    notes: str = Field(default="", max_length=2000)


@router.get("/templates")
async def list_templates(user: dict = Depends(require_roles("doctor"))):
    items = await db.rx_templates.find({"doctor_id": str(user["_id"])}, {"_id": 0}).sort("name", 1).to_list(200)
    return {"items": items}


@router.post("/templates")
async def create_template(body: TemplateIn, user: dict = Depends(require_roles("doctor"))):
    doc = {"id": str(uuid.uuid4()), "doctor_id": str(user["_id"]), "name": body.name.strip(),
           "items": body.items, "notes": body.notes, "created_at": _now()}
    await db.rx_templates.insert_one(dict(doc))
    return doc


class TemplatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    items: list[dict] | None = Field(default=None, max_length=30)


@router.patch("/templates/{template_id}")
async def rename_template(template_id: str, body: TemplatePatch, user: dict = Depends(require_roles("doctor"))):
    patch = {k: v for k, v in {"name": body.name.strip() if body.name else None, "items": body.items}.items() if v is not None}
    if not patch:
        raise HTTPException(400, "Rien à modifier")
    res = await db.rx_templates.update_one({"id": template_id, "doctor_id": str(user["_id"])}, {"$set": patch})
    if not res.matched_count:
        raise HTTPException(404, "Modèle introuvable")
    return {"ok": True}


@router.post("/templates/{template_id}/used")
async def template_used(template_id: str, user: dict = Depends(require_roles("doctor"))):
    await db.rx_templates.update_one({"id": template_id, "doctor_id": str(user["_id"])}, {"$inc": {"uses": 1}})
    return {"ok": True}



@router.delete("/templates/{template_id}")
async def delete_template(template_id: str, user: dict = Depends(require_roles("doctor"))):
    res = await db.rx_templates.delete_one({"id": template_id, "doctor_id": str(user["_id"])})
    if not res.deleted_count:
        raise HTTPException(404, "Modèle introuvable")
    return {"ok": True}


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...), user: dict = Depends(require_roles("doctor"))):
    """Transcription seule (Whisper) : le texte sert à remplir la posologie, jamais à proposer un médicament."""
    from emergentintegrations.llm.openai import OpenAISpeechToText
    state = await ai_guard(user)
    raw = await file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Enregistrement trop long")
    buf = io.BytesIO(raw)
    buf.name = file.filename or "dictee.webm"
    try:
        stt = OpenAISpeechToText(api_key=os.environ["EMERGENT_LLM_KEY"])
        res = await stt.transcribe(file=buf, model="whisper-1", response_format="json", language="fr",
                                   prompt="Posologie : 1 comprimé matin midi soir coucher, avant pendant après le repas, pendant 5 jours.")
    except Exception:
        raise HTTPException(502, "Transcription indisponible, réessayez ou utilisez la dictée du téléphone")
    await record_use(user, "dictee", state)
    return {"text": (res.text or "").strip()}
