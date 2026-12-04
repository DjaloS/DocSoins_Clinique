"""Partie H : recherche intelligente de l'annuaire (suggestions, synonymes, fautes, classement par sections)."""
import os
import re
import time
import unicodedata
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from routers.doctors import _public_query

router = APIRouter(prefix="/api/search", tags=["search"])

DEFAULT_SPECS = [
    {"id": "generaliste", "label": "Médecin généraliste", "plural": "Médecins généralistes", "values": ["Médecin généraliste", "Médecine Générale"], "synonyms": ["médecin", "docteur", "consultation générale", "généraliste", "médecine générale"]},
    {"id": "interne", "label": "Médecine interne", "plural": "Médecine interne", "values": ["Interniste", "Médecine interne"], "synonyms": ["interniste"]},
    {"id": "gyneco", "label": "Gynécologue (médecin de la femme)", "plural": "Gynécologues", "values": ["Gynécologue", "Gynécologie-Obstétrique", "Gynécologie"], "synonyms": ["gynéco", "grossesse", "gynécologie", "obstétrique"]},
    {"id": "pediatre", "label": "Pédiatre (médecin des enfants)", "plural": "Pédiatres", "values": ["Pédiatre", "Pédiatrie"], "synonyms": ["enfant", "bébé", "pédiatrie"]},
    {"id": "dentiste", "label": "Dentiste", "plural": "Dentistes", "values": ["Dentiste", "Chirurgie dentaire"], "synonyms": ["dent", "mal de dents", "dentaire"]},
    {"id": "cardiologue", "label": "Cardiologue", "plural": "Cardiologues", "values": ["Cardiologue", "Cardiologie"], "synonyms": ["cœur", "tension", "cardiologie"]},
    {"id": "dermatologue", "label": "Dermatologue", "plural": "Dermatologues", "values": ["Dermatologue", "Dermatologie"], "synonyms": ["peau", "dermatologie"]},
    {"id": "ophtalmologue", "label": "Ophtalmologue", "plural": "Ophtalmologues", "values": ["Ophtalmologue", "Ophtalmologie"], "synonyms": ["yeux", "vue", "ophtalmologie"]},
    {"id": "orl", "label": "ORL", "plural": "ORL", "values": ["ORL"], "synonyms": ["oreille", "gorge", "nez"]},
    {"id": "neurologue", "label": "Neurologue", "plural": "Neurologues", "values": ["Neurologue", "Neurologie"], "synonyms": ["neurologie", "cerveau"]},
    {"id": "traumatologue", "label": "Traumatologue", "plural": "Traumatologues", "values": ["Traumatologue", "Traumatologie"], "synonyms": ["fracture", "traumatologie"]},
    {"id": "sagefemme", "label": "Sage-femme", "plural": "Sages-femmes", "values": ["Sage-femme"], "synonyms": ["accouchement"]},
    {"id": "urgences", "label": "Urgences", "plural": "Urgences", "values": [], "synonyms": ["urgence", "urgentiste"]},
]
PLACES = {  # commune / quartier -> (lat, lng, voisins)
    "Kaloum": (9.509, -13.712, ["Dixinn", "Matam"]), "Dixinn": (9.545, -13.676, ["Kaloum", "Matam", "Ratoma"]),
    "Matam": (9.553, -13.650, ["Dixinn", "Matoto", "Ratoma"]), "Ratoma": (9.605, -13.640, ["Dixinn", "Matam", "Kipé", "Lambanyi"]),
    "Matoto": (9.580, -13.590, ["Matam", "Ratoma", "Coyah"]), "Kipé": (9.590, -13.665, ["Ratoma", "Dixinn", "Lambanyi"]),
    "Lambanyi": (9.640, -13.620, ["Ratoma", "Kipé", "Nongo"]), "Nongo": (9.650, -13.640, ["Lambanyi", "Ratoma"]),
    "Landréah": (9.540, -13.690, ["Dixinn", "Kaloum"]), "Coyah": (9.708, -13.385, ["Matoto", "Dubréka"]),
    "Dubréka": (9.790, -13.520, ["Coyah", "Ratoma"]),
    "Hamdallaye": (9.560, -13.660, ["Dixinn", "Ratoma", "Bambeto"]), "Taouyah": (9.575, -13.675, ["Kipé", "Dixinn", "Ratoma"]),
    "Bambeto": (9.585, -13.645, ["Hamdallaye", "Cosa", "Ratoma"]), "Cosa": (9.600, -13.630, ["Bambeto", "Ratoma", "Sonfonia"]),
    "Sonfonia": (9.660, -13.600, ["Cosa", "Lambanyi", "Matoto"]), "Gbessia": (9.575, -13.615, ["Matoto", "Matam"]),
}
CITIES = {  # villes du pays (hors Conakry) -> (lat, lng)
    "Conakry": (9.538, -13.677), "Kindia": (10.057, -12.865), "Boké": (10.940, -14.296), "Labé": (11.318, -12.283),
    "Mamou": (10.375, -12.092), "Kankan": (10.385, -9.306), "Faranah": (10.041, -10.743), "N'Zérékoré": (7.756, -8.818),
    "Kamsar": (10.650, -14.610), "Fria": (10.367, -13.583), "Boffa": (10.180, -14.040), "Forécariah": (9.430, -13.088),
    "Télimélé": (10.905, -13.043), "Pita": (11.054, -12.396), "Dalaba": (10.687, -12.250), "Siguiri": (11.422, -9.168),
    "Kouroussa": (10.653, -9.885), "Kérouané": (9.270, -9.012), "Dabola": (10.748, -11.110), "Kissidougou": (9.185, -10.100),
    "Guéckédou": (8.564, -10.133), "Macenta": (8.544, -9.472), "Beyla": (8.687, -8.657), "Lola": (7.802, -8.533), "Yomou": (7.569, -9.254),
}
CITY_ALIASES = {"Coyah": "Coyah", "Dubréka": "Dubréka"}  # anciennes communes du Grand Conakry devenues villes
ALL_PLACES = [*CITIES, *PLACES]
TYPES = {"cabinet": "Cabinet", "centre": "Centre médical", "clinique": "Clinique", "hopital": "Hôpital"}


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower().replace("œ", "oe"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def _lev(a: str, b: str, cap: int) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _word_score(q: str, w: str) -> int:
    """3 = égal, 2 = préfixe, 1 = faute de frappe tolérée, 0 = rien."""
    if q == w:
        return 3
    if len(q) >= 2 and w.startswith(q):
        return 2
    cap = 1 if len(q) >= 4 else 0
    cap = 2 if len(q) >= 8 else cap
    return 1 if cap and (_lev(q, w[:len(q) + 1], cap) <= cap or _lev(q, w, cap) <= cap) else 0


def text_score(query: str, text: str) -> int:
    qs, ws = norm(query).split(), norm(text).split()
    if not qs or not ws:
        return 0
    total = 0
    for q in qs:
        best = max(_word_score(q, w) for w in ws)
        if not best:
            return 0
        total += best
    return total + (2 if norm(text) == norm(query) else 0)


_cache: dict = {"at": 0.0}


async def _data() -> dict:
    """Instantané léger des médecins publics et établissements (rafraîchi toutes les 60 s)."""
    if time.time() - _cache["at"] < 60:
        return _cache
    docs = await db.doctors.find(await _public_query(), {"_id": 0, "id": 1, "name": 1, "specialty": 1, "secondary_specialties": 1, "district": 1, "city": 1,
                                                         "consultation_fee_gnf": 1, "clinic_id": 1, "is_demo": 1, "secondary_review": 1}).to_list(5000)
    clinic_ids = {d.get("clinic_id") for d in docs if d.get("clinic_id")}
    demo = {} if os.environ.get("SHOW_DEMO_DOCTORS") == "true" else {"is_demo": {"$ne": True}}
    clinics = await db.clinics.find({"$or": [{"id": {"$in": list(clinic_ids)}}, {"emergency_24h": True}, {"listed": True}], **demo}, {"_id": 0}).to_list(2000)
    s = await db.app_settings.find_one({"_id": "global"}, {"directory_specialties": 1}) or {}
    _cache.update(at=time.time(), doctors=docs, clinics=clinics, specs=s.get("directory_specialties") or DEFAULT_SPECS)
    return _cache


def approved_secondary(d: dict) -> list[str]:
    """Spécialités secondaires visibles du public : seulement celles vérifiées par l'admin."""
    rv = d.get("secondary_review") or {}
    return [s for s in d.get("secondary_specialties") or [] if rv.get(s) == "APPROVED"]


async def migrate_specialties() -> None:
    """Noms uniformes : chaque fiche prend le nom du praticien (values[0]) de la liste officielle."""
    s = await db.app_settings.find_one({"_id": "global"}, {"directory_specialties": 1}) or {}
    alias = {v: sp["values"][0] for sp in (s.get("directory_specialties") or DEFAULT_SPECS) if sp.get("values") for v in sp["values"]}
    async for d in db.doctors.find({}, {"_id": 0, "id": 1, "name": 1, "specialty": 1, "secondary_specialties": 1, "secondary_review": 1}):
        sec = [alias.get(x, x) for x in d.get("secondary_specialties") or []]
        rv = {alias.get(k, k): v for k, v in (d.get("secondary_review") or {}).items()}
        upd = {"specialty": alias.get(d.get("specialty"), d.get("specialty")), "secondary_specialties": sec, "secondary_review": rv,
               "name": re.sub(r"^Dr\.\s*", "Dr ", d.get("name") or "")}
        if any(upd[k] != d.get(k) for k in upd):
            await db.doctors.update_one({"id": d["id"]}, {"$set": upd})
    _cache["at"] = 0


async def official_specialties() -> list[str]:
    """Liste officielle (admin) : spécialité telle qu'écrite sur les fiches médecins."""
    return [s["values"][0] for s in (await _data())["specs"] if s["id"] != "urgences" and s.get("values")]


def _spec_score(spec: dict, q: str) -> int:
    return max([text_score(q, spec["label"])] + [(text_score(q, x) or -1) + 1 for x in spec["synonyms"]] + [text_score(q, v) for v in spec["values"]])


def _place(where: str | None) -> str | None:
    if not where:
        return None
    best = max(ALL_PLACES, key=lambda p: text_score(where, p))
    return best if text_score(where, best) else None


def _locs(item: dict) -> set:
    """Ville et quartier d'un médecin ou d'un établissement."""
    return {item.get("city") or item.get("ville") or "Conakry", item.get("district") or item.get("commune") or ""}


def _split_where(q: str) -> tuple[str, str | None]:
    """« pediatre ratoma » : le dernier mot peut être un quartier."""
    words = q.split()
    if len(words) > 1:
        for n in (2, 1):
            tail = " ".join(words[-n:])
            p = next((x for x in ALL_PLACES if norm(x) == norm(tail)), None)
            if p:
                return " ".join(words[:-n]), p
    return q, None


def _doctor_spec(d: dict, specs: list[dict]) -> dict | None:
    return next((s for s in specs if d.get("specialty") in s["values"]), None)


def _clinic_district(c: dict) -> str:
    return c.get("commune") or c.get("district") or ""


@router.get("/suggest")
async def suggest(q: str = Query(min_length=2, max_length=60)):
    data = await _data()
    specs = data["specs"]
    out_specs = []
    for s in specs:
        sc = _spec_score(s, q)
        if sc:
            n = sum(1 for d in data["doctors"] if d.get("specialty") in s["values"])
            if s["id"] == "urgences":
                n = sum(1 for c in data["clinics"] if c.get("emergency_24h"))
            out_specs.append((sc, {"id": s["id"], "label": s["label"], "count": n, "unit": "établissement" if s["id"] == "urgences" else "médecin"}))
    out_specs.sort(key=lambda x: (-x[0], -x[1]["count"]))
    docs = sorted(((text_score(q, d["name"].replace("Dr.", "").replace("Dr ", "")) or (text_score(q, d.get("specialty", "")) and 1), d) for d in data["doctors"]), key=lambda x: -x[0])
    clinics = sorted(((text_score(q, c.get("name", "")), c) for c in data["clinics"]), key=lambda x: -x[0])
    return {"specialties": [s for _, s in out_specs[:6]],
            "doctors": [{"id": d["id"], "name": d["name"], "specialty": d.get("specialty"), "district": d.get("district"), "city": d.get("city") or "Conakry", "example": bool(d.get("is_demo"))} for sc, d in docs[:3] if sc],
            "establishments": [{"id": c["id"], "name": c["name"], "type": TYPES.get(c.get("type"), "Cabinet"), "district": _clinic_district(c)} for sc, c in clinics[:3] if sc]}


@router.get("/places")
async def places():
    """Villes du pays d'abord, puis les communes et quartiers de Conakry."""
    return {"items": [{"name": k, "lat": v[0], "lng": v[1], "kind": "city"} for k, v in CITIES.items()]
            + [{"name": k, "lat": v[0], "lng": v[1], "kind": "district"} for k, v in PLACES.items() if k not in ("Coyah", "Dubréka")]
            + [{"name": k, "lat": PLACES[k][0], "lng": PLACES[k][1], "kind": "city"} for k in CITY_ALIASES]}


GENERIC = {"medecin", "medecins", "docteur", "docteurs", "dr", "toubib"}


async def _available(data: dict, limit: int = 3) -> list[dict]:
    """Vrais médecins triés par prochain créneau libre."""
    now = datetime.now(timezone.utc)
    today, hm = now.date().isoformat(), now.strftime("%H:%M")
    rows = await db.slots.aggregate([{"$match": {"doctor_id": {"$in": [d["id"] for d in data["doctors"]]}, "is_booked": False,
                                                 "$or": [{"date": {"$gt": today}}, {"date": today, "start_time": {"$gt": hm}}]}},
                                     {"$group": {"_id": "$doctor_id", "next": {"$min": {"$concat": ["$date", "T", "$start_time"]}}}},
                                     {"$sort": {"next": 1}}, {"$limit": limit}]).to_list(limit)
    by = {d["id"]: d for d in data["doctors"]}
    return [{"id": r["_id"], "name": by[r["_id"]]["name"], "specialty": by[r["_id"]].get("specialty"), "district": by[r["_id"]].get("district"), "city": by[r["_id"]].get("city") or "Conakry",
             "fee_gnf": by[r["_id"]].get("consultation_fee_gnf"), "next_slot": r["next"], "also": approved_secondary(by[r["_id"]]), "secondary": False}
            for r in rows if r["_id"] in by]


@router.get("/available")
async def available(limit: int = Query(4, ge=1, le=8)):
    return {"items": await _available(await _data(), limit)}


@router.get("")
async def search(q: str = Query(min_length=1, max_length=60), where: str | None = Query(None, max_length=40), spec: str | None = None):
    t0 = time.perf_counter()
    data = await _data()
    specs = data["specs"]
    q, tail_place = _split_where(q)
    multi = [p for p in (_place(x) for x in (where or "").split(",")) if p] if where and "," in where else []
    place = None if multi else (_place(where) or tail_place)
    chosen = next((s for s in specs if s["id"] == spec), None)
    generic = not chosen and norm(q) in GENERIC
    if not chosen and not generic:
        ranked = sorted(((_spec_score(s, q), s) for s in specs), key=lambda x: -x[0])
        chosen = ranked[0][1] if ranked and ranked[0][0] else None
    doctors, establishments, emergencies, secondary = [], [], [], []
    if generic:  # « médecin » : tous les médecins, généralistes d'abord
        gen = next((s for s in specs if s["id"] == "generaliste"), {"values": []})
        doctors = [d for d in data["doctors"] if d.get("specialty") in gen["values"]]
        secondary = [d for d in data["doctors"] if d.get("specialty") not in gen["values"]]
    if chosen:
        if chosen["id"] != "urgences":
            doctors = [d for d in data["doctors"] if d.get("specialty") in chosen["values"]]
            ids = {d.get("clinic_id") for d in doctors}
            secondary = [d for d in data["doctors"] if d.get("specialty") not in chosen["values"]
                         and set(approved_secondary(d)) & set(chosen["values"])]
            establishments = [c for c in data["clinics"] if c.get("type") in ("centre", "clinique", "hopital") and not c.get("emergency_24h")
                              and (c["id"] in ids or chosen["id"] in (c.get("specialties") or []))]
        emergencies = [c for c in data["clinics"] if c.get("emergency_24h") and (chosen["id"] == "urgences" or chosen["id"] in (c.get("specialties") or []))]
    else:  # nom de médecin ou d'établissement
        if not generic:
            doctors = [d for d in data["doctors"] if text_score(q, d["name"].replace("Dr.", "").replace("Dr ", ""))]
            establishments = [c for c in data["clinics"] if text_score(q, c.get("name", ""))]
    sec_mode = "other" if generic else "secondary"
    slots = {}
    if doctors or secondary:
        now = datetime.now(timezone.utc)
        today, hm = now.date().isoformat(), now.strftime("%H:%M")
        rows = await db.slots.aggregate([{"$match": {"doctor_id": {"$in": [d["id"] for d in doctors + secondary]}, "is_booked": False,
                                                     "$or": [{"date": {"$gt": today}}, {"date": today, "start_time": {"$gt": hm}}]}},
                                         {"$group": {"_id": "$doctor_id", "next": {"$min": {"$concat": ["$date", "T", "$start_time"]}}}}]).to_list(500)
        slots = {r["_id"]: r["next"] for r in rows}
    near = set(PLACES.get(place, (0, 0, []))[2]) if place else set()
    if multi:
        near = set(multi)

    def rank(item: dict) -> int:
        locs = _locs(item)
        return 0 if (not place and not multi) or place in locs or (multi and locs & near) else 1 if locs & near else 2
    doctors.sort(key=lambda d: (rank(d), slots.get(d["id"]) or "9999"))
    secondary.sort(key=lambda d: (rank(d), slots.get(d["id"]) or "9999"))
    sec_ids = {d["id"] for d in secondary} if sec_mode == "secondary" else set()
    doctors = doctors + secondary
    in_place = [d for d in doctors if rank(d) == 0]
    clinic_names = {c["id"]: c["name"] for c in data["clinics"]}
    count_by_clinic = {}
    for d in doctors:
        count_by_clinic[d.get("clinic_id")] = count_by_clinic.get(d.get("clinic_id"), 0) + 1
    for lst in (establishments, emergencies):
        lst.sort(key=rank)
    res = {
        "query": q, "place": place or (", ".join(multi) if multi else None), "specialty": {"id": chosen["id"], "label": chosen["label"], "plural": chosen.get("plural") or chosen["label"]} if chosen else None,
        "doctors": [{"id": d["id"], "name": d["name"], "specialty": d.get("specialty"), "district": d.get("district"), "city": d.get("city") or "Conakry", "fee_gnf": d.get("consultation_fee_gnf"),
                     "next_slot": slots.get(d["id"]), "clinic": clinic_names.get(d.get("clinic_id")), "example": bool(d.get("is_demo")),
                     "secondary": d["id"] in sec_ids, "also": approved_secondary(d)} for d in doctors[:30]],
        "establishments": [{"id": c["id"], "name": c["name"], "type": TYPES.get(c.get("type"), "Cabinet"), "district": _clinic_district(c),
                            "doctors": count_by_clinic.get(c["id"], 0)} for c in establishments[:20]],
        "emergencies": [{"id": c["id"], "name": c["name"], "district": _clinic_district(c), "type": TYPES.get(c.get("type"), "Hôpital")} for c in emergencies[:10]],
        "in_place": len(in_place), "neighbors": [] if multi else sorted(near), "generic": generic,
        "available": await _available(data) if not doctors else [],
    }
    res["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return res


class SpecIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{2,30}$")
    label: str = Field(min_length=2, max_length=60)
    plural: str | None = Field(None, max_length=60)
    values: list[str] = Field(default_factory=list, max_length=10)
    synonyms: list[str] = Field(default_factory=list, max_length=40)


class SpecsIn(BaseModel):
    items: list[SpecIn] = Field(min_length=1, max_length=60)


@router.get("/admin/specialties")
async def admin_specs(user: dict = Depends(require_roles("admin"))):
    return {"items": (await _data())["specs"]}


@router.put("/admin/specialties")
async def save_specs(body: SpecsIn, user: dict = Depends(require_roles("admin"))):
    items = [s.model_dump() for s in body.items]
    await db.app_settings.update_one({"_id": "global"}, {"$set": {"directory_specialties": items}}, upsert=True)
    _cache["at"] = 0
    return {"items": items}


class ClinicDirIn(BaseModel):
    type: str = Field(pattern="^(cabinet|centre|clinique|hopital)$")
    specialties: list[str] = Field(default_factory=list, max_length=30)
    emergency_24h: bool = False
    listed: bool = True


@router.get("/admin/clinics")
async def admin_clinics(user: dict = Depends(require_roles("admin"))):
    return {"items": await db.clinics.find({}, {"_id": 0, "id": 1, "name": 1, "commune": 1, "type": 1, "specialties": 1, "emergency_24h": 1}).to_list(500)}


@router.put("/admin/clinics/{clinic_id}")
async def save_clinic(clinic_id: str, body: ClinicDirIn, user: dict = Depends(require_roles("admin"))):
    res = await db.clinics.update_one({"id": clinic_id}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(404, "Établissement introuvable")
    _cache["at"] = 0
    return {"ok": True}


@router.get("/admin/secondary")
async def admin_secondary(user: dict = Depends(require_roles("admin"))):
    docs = await db.doctors.find({"secondary_specialties.0": {"$exists": True}},
                                 {"_id": 0, "id": 1, "name": 1, "specialty": 1, "secondary_specialties": 1, "secondary_review": 1}).to_list(1000)
    return {"items": docs}


class SecondaryIn(BaseModel):
    specialty: str = Field(min_length=2, max_length=60)
    action: str = Field(pattern="^(approve|remove)$")


@router.put("/admin/doctors/{doctor_id}/secondary")
async def review_secondary(doctor_id: str, body: SecondaryIn, user: dict = Depends(require_roles("admin"))):
    from routers.audit import log_admin_action
    d = await db.doctors.find_one({"id": doctor_id}, {"secondary_specialties": 1})
    if not d or body.specialty not in (d.get("secondary_specialties") or []):
        raise HTTPException(404, "Cette spécialité secondaire n'est pas sur la fiche de ce médecin")
    if body.action == "remove":
        res = await db.doctors.update_one({"id": doctor_id}, {"$pull": {"secondary_specialties": body.specialty},
                                                              "$unset": {f"secondary_review.{body.specialty}": ""}})
    else:
        res = await db.doctors.update_one({"id": doctor_id, "secondary_specialties": body.specialty},
                                          {"$set": {f"secondary_review.{body.specialty}": "APPROVED"}})
    if not res.matched_count:
        raise HTTPException(404, "Médecin ou spécialité introuvable")
    await log_admin_action(str(user["_id"]), f"SECONDARY_{body.action.upper()}", doctor_id, body.specialty)
    _cache["at"] = 0
    return {"ok": True}
