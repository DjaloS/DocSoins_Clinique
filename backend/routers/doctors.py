"""Annuaire des médecins en Guinée : recherche par spécialité, ville et quartier."""
import os
from datetime import datetime, timezone

import asyncio
import re
import unicodedata
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Response
from storage import put_object, get_object, APP_NAME
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from trusted_device import assert_step_up
from settings_store import get_settings

router = APIRouter(prefix="/api/doctors", tags=["doctors"])

SPECIALTIES = ["Médecine Générale", "Pédiatrie", "Gynécologie-Obstétrique", "Cardiologie",
               "Dermatologie", "Ophtalmologie", "Neurologie", "Traumatologie"]
DISTRICTS = ["Kaloum", "Dixinn", "Matam", "Ratoma", "Matoto", "Kipé", "Landréah", "Nongo", "Lambanyi", "Hamdallaye", "Taouyah",
             "Bambeto", "Cosa", "Sonfonia", "Gbessia"]  # communes et quartiers de Conakry
CITIES = ["Conakry", "Kindia", "Boké", "Labé", "Mamou", "Kankan", "Faranah", "N'Zérékoré", "Coyah", "Dubréka", "Kamsar", "Fria",
          "Boffa", "Forécariah", "Télimélé", "Pita", "Dalaba", "Siguiri", "Kouroussa", "Kérouané", "Dabola", "Kissidougou",
          "Guéckédou", "Macenta", "Beyla", "Lola", "Yomou"]


async def migrate_cities() -> None:
    """Fiches sans ville : Coyah et Dubréka deviennent des villes, le reste est à Conakry."""
    await db.doctors.update_many({"city": {"$exists": False}, "district": {"$in": ["Coyah", "Dubréka"]}}, [{"$set": {"city": "$district"}}])
    await db.doctors.update_many({"city": {"$exists": False}}, {"$set": {"city": "Conakry"}})


def _clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


async def _video_enabled_global() -> bool:
    return (await get_settings()).get("video_teleconsultation_enabled", False)


@router.get("/meta")
async def meta():
    from routers.search import official_specialties
    return {"specialties": await official_specialties(), "districts": DISTRICTS, "cities": CITIES}


SIG_PREFIX = "data:image/png;base64,"


class SignatureIn(BaseModel):
    data_url: str = Field(max_length=300_000)


async def _my_doctor(user: dict) -> dict:
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1, "signature_png": 1, "signature_updated_at": 1})
    if not d:
        raise HTTPException(404, "Profil médecin introuvable")
    return d


@router.get("/me")
async def my_profile(user: dict = Depends(require_roles("doctor"))):
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "signature_png": 0})
    if not d:
        raise HTTPException(404, "Profil médecin introuvable")
    from routers.clinic_mode import is_clinic_doctor
    if await is_clinic_doctor(str(user["_id"])):
        d.pop("consultation_fee_gnf", None)
    return d


@router.get("/me/signature")
async def get_signature(user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    return {"data_url": d.get("signature_png"), "updated_at": d.get("signature_updated_at")}


@router.put("/me/signature")
async def save_signature(body: SignatureIn, user: dict = Depends(require_roles("doctor"))):
    if not body.data_url.startswith(SIG_PREFIX):
        raise HTTPException(400, "Format de signature invalide (PNG attendu)")
    assert_step_up(user)
    d = await _my_doctor(user)
    now = datetime.now(timezone.utc).isoformat()
    await db.doctors.update_one({"id": d["id"]}, {"$set": {"signature_png": body.data_url, "signature_updated_at": now}})
    return {"data_url": body.data_url, "updated_at": now}


async def future_slot_doctor_ids() -> list[str]:
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    return await db.slots.distinct("doctor_id", {"is_booked": False, "$or": [
        {"date": {"$gt": today}}, {"date": today, "start_time": {"$gt": now.strftime("%H:%M")}}]})


HAS_SCHEDULE = {"$or": [{f"schedule.days.{i}.0": {"$exists": True}} for i in range(7)]}
PHONE_RE = r"^\+224 ?[36]\d{2} ?\d{2} ?\d{2} ?\d{2}$"
# Téléphone du cabinet au format +224 obligatoire ; les fiches déjà visibles avant la règle restent visibles (phone_grandfathered).
HAS_PHONE = {"$or": [{"phone": {"$regex": PHONE_RE}}, {"phone_grandfathered": True}]}


def phone_ok(d: dict) -> bool:
    return bool(re.match(PHONE_RE, d.get("phone") or ""))


def format_phone(raw: str | None) -> str | None:
    if not (raw or "").strip():
        return None
    digits = re.sub(r"\D", "", raw)
    local = digits[3:] if digits.startswith("224") and len(digits) == 12 else digits
    if len(local) != 9 or local[0] not in "36":
        raise HTTPException(400, "Téléphone du cabinet au format +224 6XX XX XX XX")
    return f"+224 {local[:3]} {local[3:5]} {local[5:7]} {local[7:]}"


async def migrate_phone_rule() -> None:
    """Une seule fois : les fiches visibles sans téléphone valide le restent (bandeau jusqu'à l'ajout du numéro)."""
    if await db.settings.find_one({"key": "phone_rule_migrated"}):
        return
    q = await _public_query()
    q.pop("$and", None)
    q["$and"] = [HAS_SCHEDULE]
    await db.doctors.update_many({**q, "phone": {"$not": {"$regex": PHONE_RE}}}, {"$set": {"phone_grandfathered": True}})
    await db.settings.insert_one({"key": "phone_rule_migrated", "at": datetime.now(timezone.utc).isoformat()})


def has_schedule(d: dict) -> bool:
    return any((d.get("schedule") or {}).get("days", {}).get(str(i)) for i in range(7))


async def _public_query() -> dict:
    """Annuaire public : validé, non suspendu, spécialité, quartier, adresse, téléphone +224, tarif et horaires (photo facultative)."""
    return {"is_verified_by_admin": True, "status": {"$ne": "SUSPENDED"}, "admin_hidden": {"$ne": True}, "$and": [HAS_SCHEDULE, HAS_PHONE], "is_test": {"$ne": True},
            "specialty": {"$regex": r"\S"}, "district": {"$regex": r"\S"}, "address": {"$regex": r"\S"},
            **({} if os.environ.get("SHOW_DEMO_DOCTORS") == "true" else {"is_demo": {"$ne": True}}),
            "consultation_fee_gnf": {"$gt": 0}}


@router.get("")
async def list_doctors(
    specialty: str | None = None,
    district: str | None = None,
    city: str | None = None,
    q: str | None = None,
    mode: str | None = None,  # IN_PERSON | VIDEO
    limit: int = Query(20, le=50),
    skip: int = 0,
):
    query: dict = await _public_query()
    if specialty:
        query["specialty"] = specialty
    if district:
        query["district"] = district
    if city:
        query["city"] = city
    if q:  # $and : ne jamais écraser la règle « horaires » ($or) de _public_query
        query = {"$and": [query, {"$or": [{"name": {"$regex": re.escape(q), "$options": "i"}}, {"specialty": {"$regex": re.escape(q[:6]), "$options": "i"}}]}]}

    video_global = await _video_enabled_global()
    projection = {"_id": 0, "signature_png": 0, "languages": 0}  # langues : jamais sur les cartes ni en critère
    cursor = db.doctors.find(query, projection).sort([("review_count", -1), ("rating_avg", -1)]).skip(skip).limit(limit)
    items = await cursor.to_list(limit)
    for d in items:
        d["video_available"] = bool(video_global and d.get("is_telemed_approved") and d.get("telemed_active_by_user"))
    if mode == "VIDEO":
        items = [d for d in items if d["video_available"]]
    total = await db.doctors.count_documents(query)
    any_video = video_global and await db.doctors.count_documents({**await _public_query(), "is_telemed_approved": True, "telemed_active_by_user": True}) > 0
    return {"items": items, "total": total, "video_global_enabled": video_global, "any_video": any_video}


@router.get("/popular-searches")
async def popular_searches():
    """Recherches fréquentes : couples spécialité + ville ayant au moins un médecin visible (toutes villes)."""
    rows = await db.doctors.aggregate([{"$match": await _public_query()},
                                       {"$group": {"_id": {"s": "$specialty", "c": {"$ifNull": ["$city", "Conakry"]}}, "n": {"$sum": 1}}},
                                       {"$sort": {"n": -1, "_id.s": 1, "_id.c": 1}}, {"$limit": 12}]).to_list(12)
    return {"items": [{"specialty": r["_id"]["s"], "city": r["_id"]["c"], "count": r["n"]} for r in rows if r["_id"].get("s") and r["_id"].get("c")]}


seo_router = APIRouter(tags=["seo"])
STATIC_PAGES = ["/", "/annuaire", "/inscription-pro", "/a-propos", "/aide", "/messages-frauduleux", "/conditions-utilisation",
                "/politique-confidentialite", "/mentions-legales", "/cookies"]


@seo_router.get("/api/sitemap.xml")
async def sitemap():
    """Pages publiques seulement : accueil, annuaire (spécialité + ville réelles), fiches médecins visibles."""
    from urllib.parse import urlencode
    from xml.sax.saxutils import escape
    base = os.environ["FRONTEND_URL"].rstrip("/")
    urls = [base + p for p in STATIC_PAGES]
    urls += [f"{base}/annuaire?{urlencode({'specialty': p['specialty'], 'city': p['city']})}" for p in (await popular_searches())["items"]]
    urls += [f"{base}/medecin/{d['id']}" async for d in db.doctors.find(await _public_query(), {"_id": 0, "id": 1})]
    body = "".join(f"<url><loc>{escape(u)}</loc></url>" for u in urls)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>',
                    media_type="application/xml")


@router.get("/{doctor_id}")
async def get_doctor(doctor_id: str):
    d = await db.doctors.find_one({"$and": [await _public_query(), {"id": doctor_id}]}, {"_id": 0, "signature_png": 0})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    video_global = await _video_enabled_global()
    d["video_available"] = bool(video_global and d.get("is_telemed_approved") and d.get("telemed_active_by_user"))
    active = await active_methods()
    d["payment_methods"] = [m for m in (d.get("payment_methods") or ["CASH"]) if m in active] or ["CASH"]
    from routers.search import approved_secondary
    d["secondary_specialties"] = approved_secondary(d)
    d.pop("secondary_review", None)
    return d


async def active_methods() -> list[str]:
    s = (await db.app_settings.find_one({"_id": "global"}) or {}).get("payment_methods_active") or {"CASH": True}
    return [m for m, ok in s.items() if ok]


async def visibility(d: dict) -> list[dict]:
    """Conditions de visibilité non remplies (mêmes règles que _public_query), avec l'endroit où corriger."""
    missing = []
    prof = "/medecin?v=cabinet&s=profil"
    for k, lbl in (("specialty", "Spécialité"), ("district", "Quartier"), ("address", "Adresse du cabinet")):
        if not (d.get(k) or "").strip():
            missing.append({"key": k, "label": lbl, "link": prof})
    if not phone_ok(d):
        missing.append({"key": "phone", "label": "Téléphone du cabinet (+224)", "link": prof})
    if not (d.get("consultation_fee_gnf") or 0) > 0:
        missing.append({"key": "fee", "label": "Tarif de consultation", "link": "/medecin?v=cabinet&s=profil"})
    if not has_schedule(d):
        missing.append({"key": "slots", "label": "Au moins un jour d'horaires", "link": "/medecin?v=cabinet&s=horaires"})
    if not d.get("is_verified_by_admin"):
        missing.append({"key": "verified", "label": "Validation par DocSoins (en cours)", "link": None})
    if d.get("status") == "SUSPENDED":
        missing.append({"key": "suspended", "label": "Compte suspendu", "link": None})
    if d.get("is_demo"):
        missing.append({"key": "demo", "label": "Profil de démonstration", "link": None})
    return missing


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    specialty: str = Field(min_length=2, max_length=60)
    secondary_specialties: list[str] = Field(default_factory=list, max_length=3)
    onmg_number: str | None = Field(None, max_length=40)
    address: str | None = Field(None, max_length=200)
    district: str | None = Field(None, max_length=60)
    city: str = Field("Conakry", max_length=40)
    phone: str | None = Field(None, max_length=30)
    languages: list[str] = Field(default_factory=list, max_length=8)
    bio: str | None = Field(None, max_length=600)
    consultation_fee_gnf: int = Field(0, ge=0, le=10_000_000)
    refund_deadline_hours: int = 24


@router.patch("/me")
async def update_my_profile(body: ProfileIn, user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    from routers.search import official_specialties
    official = await official_specialties()
    from routers.search import _data as _sdata
    alias = {v: s["values"][0] for s in (await _sdata())["specs"] if s.get("values") for v in s["values"]}
    body.specialty = alias.get(body.specialty, body.specialty)
    body.secondary_specialties = [alias.get(s, s) for s in body.secondary_specialties]
    for k in ("name", "address", "district", "phone", "onmg_number", "bio"):
        if isinstance(getattr(body, k), str):
            setattr(body, k, getattr(body, k).strip())
    body.phone = format_phone(body.phone)
    body.languages = sorted(dict.fromkeys(x.strip()[:40] for x in body.languages if x.strip()), key=lambda x: unicodedata.normalize("NFD", x).lower())
    if body.specialty not in official:
        raise HTTPException(400, "Choisissez la spécialité principale dans la liste officielle")
    if body.city not in CITIES:
        raise HTTPException(400, "Choisissez la ville dans la liste")
    if body.refund_deadline_hours not in (2, 24, 48):
        raise HTTPException(400, "Délai de remboursement : 2 h, 24 h ou 48 h")
    sec = list(dict.fromkeys(s for s in body.secondary_specialties if s != body.specialty))
    if any(s not in official for s in sec):
        raise HTTPException(400, "Spécialités secondaires : uniquement la liste officielle")
    old = await db.doctors.find_one({"id": d["id"]}, {"secondary_specialties": 1, "secondary_review": 1}) or {}
    review = {s: v for s, v in (old.get("secondary_review") or {}).items() if s in sec}
    from routers.clinic_mode import is_clinic_doctor
    keep_fee = await is_clinic_doctor(str(user["_id"]))
    await db.doctors.update_one({"id": d["id"]}, {"$set": {**body.model_dump(exclude={"consultation_fee_gnf"} if keep_fee else None), "secondary_specialties": sec,
                                                          "secondary_review": {s: review.get(s, "PENDING") for s in sec}},
                                                 **({"$unset": {"phone_grandfathered": ""}} if body.phone else {})})
    from routers import search as _search
    _search._cache["at"] = 0
    return await my_profile(user)


PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}


@router.post("/me/photo")
async def upload_photo(file: UploadFile = File(...), user: dict = Depends(require_roles("doctor"))):
    if file.content_type not in PHOTO_TYPES:
        raise HTTPException(400, "Format non accepté : JPG, PNG, WEBP ou HEIC uniquement")
    data = await file.read()
    if len(data) > 2_000_000:
        raise HTTPException(400, "Photo trop lourde (2 Mo maximum)")
    d = await _my_doctor(user)
    ts = int(datetime.now(timezone.utc).timestamp())
    path = f"{APP_NAME}/doctor-photos/{d['id']}-{ts}.jpg"
    try:
        await asyncio.to_thread(put_object, path, data, file.content_type)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "Le stockage des photos ne répond pas, réessayez") from e
    url = f"/api/doctors/{d['id']}/photo?v={ts}"
    await db.doctors.update_one({"id": d["id"]}, {"$set": {"photo_url": url, "photo_path": path, "photo_type": file.content_type}})
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"avatar_url": url}})
    return {"photo_url": url}


@router.delete("/me/photo")
async def delete_photo(user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    await db.doctors.update_one({"id": d["id"]}, {"$set": {"photo_url": None}, "$unset": {"photo_path": ""}})
    await db.users.update_one({"_id": user["_id"]}, {"$unset": {"avatar_url": ""}})
    return {"photo_url": None}


@router.get("/{doctor_id}/photo")
async def get_photo(doctor_id: str):
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "photo_path": 1})
    if not d or not d.get("photo_path"):
        raise HTTPException(404, "Pas de photo")
    data, ctype = await asyncio.to_thread(get_object, d["photo_path"])
    return Response(data, media_type=ctype, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/payment-methods/active")
async def active_methods_public():
    return {"active": await active_methods()}


@router.get("/visibility/me")
async def my_visibility(user: dict = Depends(require_roles("doctor"))):
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Profil médecin introuvable")
    if d.get("is_demo"):  # compte de démonstration : jamais dans l'annuaire, pas de liste « Il manque »
        return {"visible": False, "demo": True, "missing": [], "payout_status": d.get("payout_status") or "INCOMPLETE"}
    blocking = await visibility(d)
    prof = "/medecin?v=cabinet&s=profil"
    # Fiche déjà visible avant la règle du téléphone : reste visible, mais le bandeau s'affiche.
    visible = not [m for m in blocking if not (m["key"] == "phone" and d.get("phone_grandfathered"))]
    optional = [{"key": k, "label": lbl, "link": prof} for k, lbl, f in (("photo", "Photo", "photo_url"), ("onmg", "N° d'Ordre (ONMG)", "onmg_number")) if not d.get(f)]
    # Jauge : 9 éléments ; manquants triés, bloquants d'abord.
    checks = [("photo", "Photo", prof, bool(d.get("photo_url"))), ("specialty", "Spécialité", prof, bool((d.get("specialty") or "").strip())),
              ("place", "Quartier et adresse", prof, bool((d.get("district") or "").strip() and (d.get("address") or "").strip())),
              ("phone", "Téléphone du cabinet (+224)", prof, phone_ok(d)),
              ("fee", "Tarif de consultation", "/medecin?v=cabinet&s=profil", (d.get("consultation_fee_gnf") or 0) > 0),
              ("slots", "Horaires", "/medecin?v=cabinet&s=horaires", has_schedule(d)), ("onmg", "N° d'Ordre (ONMG)", prof, bool(d.get("onmg_number"))),
              ("signature", "Signature", "/medecin?v=cabinet&s=signature", bool(d.get("signature_png"))),
              ("bio", "Présentation courte", prof, bool((d.get("bio") or "").strip()))]
    block_keys = {"specialty", "place", "phone", "fee", "slots"}
    todo = sorted([c for c in checks if not c[3]], key=lambda c: c[0] not in block_keys)
    completion = {"percent": round(100 * sum(c[3] for c in checks) / len(checks)),
                  "missing": [{"key": k, "label": lbl, "link": ln, "blocking": k in block_keys} for k, lbl, ln, _ in todo]}
    return {"visible": visible, "demo": False, "missing": blocking, "optional": optional, "completion": completion,
            "payout_status": d.get("payout_status") or "INCOMPLETE"}


class TelemedToggle(BaseModel):
    telemed_active_by_user: bool


@router.patch("/{doctor_id}/telemed")
async def toggle_telemed(doctor_id: str, body: TelemedToggle, user: dict = Depends(require_roles("doctor", "admin"))):
    d = await db.doctors.find_one({"id": doctor_id})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    if user["role"] == "doctor" and d.get("user_id") != str(user["_id"]):
        raise HTTPException(403, "Ce n'est pas votre profil")
    if not d.get("is_telemed_approved"):
        raise HTTPException(400, "La téléconsultation doit d'abord être approuvée par l'administrateur")
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"telemed_active_by_user": body.telemed_active_by_user}})
    return {"id": doctor_id, "telemed_active_by_user": body.telemed_active_by_user}
