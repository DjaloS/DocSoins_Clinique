"""Moyens d'encaissement des médecins (chiffrés) : l'argent des consultations va directement au médecin, jamais à DocSoins.
Aucun versement automatique, aucun transfert : structure prête pour un futur paiement partagé Djomy (sous-marchands)."""
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from notify import notify_user
from mailer import deliver
from security import encrypt_json, decrypt_json
from trusted_device import assert_step_up

router = APIRouter(prefix="/api/payout", tags=["payout"])
SENSITIVE = ("orange", "mtn", "rib")
LABELS = {"cash": "Espèces", "card": "Carte au cabinet", "orange": "Orange Money", "mtn": "MTN MoMo", "rib": "Compte bancaire (RIB)"}
PREFIX = {"orange": ("61", "62"), "mtn": ("66",)}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def norm_phone(v: str, kind: str) -> str:
    d = re.sub(r"\D", "", v or "")
    if d.startswith("00224"):
        d = d[5:]
    elif d.startswith("224") and len(d) == 12:
        d = d[3:]
    if len(d) != 9 or not d.startswith(PREFIX[kind]):
        op = "Orange (61/62…)" if kind == "orange" else "MTN (66…)"
        raise HTTPException(400, f"Numéro {LABELS[kind]} invalide : 9 chiffres guinéens {op}, ex. +224 6XX XX XX XX")
    return f"+224{d}"


def norm_rib(v: str) -> str:
    r = re.sub(r"[\s-]", "", v or "").upper()
    if not re.fullmatch(r"[A-Z0-9]{10,34}", r):
        raise HTTPException(400, "RIB invalide : 10 à 34 lettres ou chiffres")
    return r


def mask(v: str | None) -> str | None:
    return f"•••• {v[-4:]}" if v else None


def methods_of(data: dict) -> list[str]:
    return [m for m, ok in (("CASH", data.get("cash")), ("ORANGE_MONEY", data.get("orange") and data.get("orange_on", True)),
                            ("MTN_MOMO", data.get("mtn") and data.get("mtn_on", True)), ("CARD", data.get("card"))) if ok]


def status_of(data: dict, pending: bool) -> str:
    if pending:
        return "PENDING_CHANGE"
    return "COMPLETE" if methods_of(data) else "INCOMPLETE"


class PayoutIn(BaseModel):
    cash: bool = False
    card: bool = False
    orange_on: bool | None = None
    mtn_on: bool | None = None
    orange: str | None = Field(default=None, max_length=30)
    mtn: str | None = Field(default=None, max_length=30)
    rib: str | None = Field(default=None, max_length=60)


def _apply(current: dict, body: PayoutIn) -> dict:
    """None = inchangé, chaîne vide = supprimé."""
    new = {**current, "cash": body.cash, "card": body.card}
    for k in ("orange_on", "mtn_on"):
        if getattr(body, k) is not None:
            new[k] = getattr(body, k)
    for k, fn in (("orange", lambda v: norm_phone(v, "orange")), ("mtn", lambda v: norm_phone(v, "mtn")), ("rib", norm_rib)):
        val = getattr(body, k)
        if val is not None:
            new[k] = fn(val) if val.strip() else None
    return new


async def _load(doctor_id: str) -> dict:
    return await db.doctor_payout.find_one({"doctor_id": doctor_id}, {"_id": 0}) or {"doctor_id": doctor_id}


def _data(doc: dict) -> dict:
    return (decrypt_json(doc["enc"]) or {}) if doc.get("enc") else {}


def _view(doc: dict) -> dict:
    d = _data(doc)
    pend = (decrypt_json(doc["pending"]["enc"]) or {}) if doc.get("pending") else None
    out = {"cash": bool(d.get("cash", True)), "card": bool(d.get("card")), "orange": mask(d.get("orange")), "mtn": mask(d.get("mtn")),
           "orange_on": bool(d.get("orange") and d.get("orange_on", True)), "mtn_on": bool(d.get("mtn") and d.get("mtn_on", True)),
           "rib": mask(d.get("rib")), "methods": methods_of(d), "status": status_of(d, bool(pend)), "updated_at": doc.get("updated_at")}
    if pend:
        out["pending"] = {"cash": bool(pend.get("cash")), "card": bool(pend.get("card")), "orange": mask(pend.get("orange")),
                          "mtn": mask(pend.get("mtn")), "rib": mask(pend.get("rib")), "by": doc["pending"]["by_name"],
                          "created_at": doc["pending"]["created_at"]}
    return out


async def _log(doctor_id: str, old: dict, new: dict, user: dict, status: str):
    rows = [{"id": str(uuid.uuid4()), "doctor_id": doctor_id, "field": k, "old": mask(old.get(k)) if k in SENSITIVE else old.get(k),
             "new": mask(new.get(k)) if k in SENSITIVE else new.get(k), "by": user.get("name") or user.get("email"),
             "by_role": user["role"], "status": status, "at": _now()}
            for k in ("cash", "card", "orange_on", "mtn_on", *SENSITIVE) if bool(old.get(k)) != bool(new.get(k)) or old.get(k) != new.get(k)]
    if rows:
        await db.payout_log.insert_many(rows)
    return rows


async def _save(doctor: dict, new: dict):
    await db.doctor_payout.update_one({"doctor_id": doctor["id"]}, {"$set": {"enc": encrypt_json(new), "updated_at": _now()},
                                                                   "$unset": {"pending": ""}}, upsert=True)
    await db.doctors.update_one({"id": doctor["id"]}, {"$set": {"payment_methods": methods_of(new), "payout_status": status_of(new, False)}})


async def _alert(doctor: dict, fields: list[str]):
    user = await db.users.find_one({"_id": ObjectId(doctor["user_id"])}) if doctor.get("user_id") else None
    if user:
        await deliver(user, "security", "Alerte de sécurité : moyens d'encaissement modifiés",
                      [f"Modification : {', '.join(LABELS[f] for f in fields)}.", "Si ce n'est pas vous, contactez immédiatement contact@docsoins.com."])


async def _my_doctor(user: dict) -> dict:
    d = await db.doctors.find_one({"user_id": str(user["_id"])}, {"_id": 0, "id": 1, "user_id": 1, "is_verified_by_admin": 1, "name": 1})
    if not d:
        raise HTTPException(404, "Profil médecin introuvable")
    if not d.get("is_verified_by_admin"):
        raise HTTPException(403, "Disponible après la validation de votre compte par l'équipe DocSoins")
    return d


@router.get("/me")
async def my_payout(user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    doc = await _load(d["id"])
    log = await db.payout_log.find({"doctor_id": d["id"]}, {"_id": 0}).sort("at", -1).to_list(30)
    return {**_view(doc), "log": log}


@router.put("/me")
async def save_my_payout(body: PayoutIn, user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    doc = await _load(d["id"])
    old = _data(doc)
    new = _apply(old, body)
    changed = [k for k in SENSITIVE if new.get(k) != old.get(k)]
    if changed:
        assert_step_up(user)
    await _log(d["id"], old, new, user, "APPLIED")
    await _save(d, new)
    if changed:
        await _alert(d, changed)
    return _view(await _load(d["id"]))


@router.post("/me/pending/confirm")
async def confirm_pending(user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    doc = await _load(d["id"])
    if not doc.get("pending"):
        raise HTTPException(404, "Aucune modification en attente")
    assert_step_up(user)
    old, new = _data(doc), decrypt_json(doc["pending"]["enc"]) or {}
    await _log(d["id"], old, new, user, "CONFIRMED")
    await _save(d, new)
    await _alert(d, [k for k in SENSITIVE if new.get(k) != old.get(k)] or ["cash"])
    return _view(await _load(d["id"]))


@router.post("/me/pending/reject")
async def reject_pending(user: dict = Depends(require_roles("doctor"))):
    d = await _my_doctor(user)
    await db.doctor_payout.update_one({"doctor_id": d["id"]}, {"$unset": {"pending": ""}})
    await db.doctors.update_one({"id": d["id"]}, {"$set": {"payout_status": status_of(_data(await _load(d["id"])), False)}})
    await db.payout_log.insert_one({"id": str(uuid.uuid4()), "doctor_id": d["id"], "field": "pending", "old": None, "new": None,
                                    "by": user.get("name"), "by_role": "doctor", "status": "REJECTED", "at": _now()})
    return _view(await _load(d["id"]))


@router.get("/admin/doctors")
async def admin_list(user: dict = Depends(require_roles("admin"))):
    docs = await db.doctors.find({"is_verified_by_admin": True, "is_demo": {"$ne": True}}, {"_id": 0}).sort("name", 1).to_list(500)
    from routers.doctors import visibility
    out = []
    for d in docs:
        miss = await visibility(d)
        out.append({"id": d["id"], "name": d["name"], "specialty": d.get("specialty"), **_view(await _load(d["id"])),
                    "visible": not miss, "missing": [m["label"] for m in miss]})
    return {"items": out}


@router.get("/admin/{doctor_id}/log")
async def admin_log(doctor_id: str, user: dict = Depends(require_roles("admin"))):
    return {"items": await db.payout_log.find({"doctor_id": doctor_id}, {"_id": 0}).sort("at", -1).to_list(100)}


@router.put("/admin/{doctor_id}")
async def admin_propose(doctor_id: str, body: PayoutIn, user: dict = Depends(require_roles("admin"))):
    """L'admin aide le médecin : la modification reste en attente jusqu'à confirmation par le médecin (code 2FA)."""
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "id": 1, "user_id": 1, "name": 1})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    doc = await _load(doctor_id)
    old = _data(doc)
    new = _apply(old, body)
    await db.doctor_payout.update_one({"doctor_id": doctor_id}, {"$set": {"pending": {
        "enc": encrypt_json(new), "by_id": str(user["_id"]), "by_name": user.get("name") or user.get("email"), "created_at": _now()}}}, upsert=True)
    await db.doctors.update_one({"id": doctor_id}, {"$set": {"payout_status": "PENDING_CHANGE"}})
    await _log(doctor_id, old, new, user, "PENDING")
    u = await db.users.find_one({"_id": ObjectId(d["user_id"])}) if d.get("user_id") else None
    if u:
        await notify_user(u, "DocSoins : l'équipe DocSoins a préparé une modification de vos moyens d'encaissement. "
                             "Confirmez-la avec votre code dans « Mes moyens d'encaissement ».", subject="Modification à confirmer")
    return _view(await _load(doctor_id))


async def send_payout_reminders() -> int:
    """1er rappel 3 jours après la validation, puis 1 par mois ; arrêt dès que la page est remplie ou après 3 relances."""
    now = datetime.now(timezone.utc)
    limit, month = (now - timedelta(days=3)).isoformat(), (now - timedelta(days=30)).isoformat()
    n = 0
    async for d in db.doctors.find({"is_verified_by_admin": True, "is_demo": {"$ne": True}, "verified_at": {"$lte": limit},
                                    "payout_status": {"$nin": ["COMPLETE", "PENDING_CHANGE"]}, "payout_reminders": {"$not": {"$gte": 3}},
                                    "$or": [{"payout_reminder_at": None}, {"payout_reminder_at": {"$lte": month}}]},
                                   {"_id": 0, "id": 1, "user_id": 1}):
        if await db.doctor_payout.find_one({"doctor_id": d["id"], "enc": {"$exists": True}}, {"_id": 1}):
            continue
        u = await db.users.find_one({"_id": ObjectId(d["user_id"])}) if d.get("user_id") else None
        if u:
            base = os.environ.get("FRONTEND_URL", "").rstrip("/")
            await deliver(u, "payout_reminder", "Ajoutez vos moyens d'encaissement",
                          ["Renseignez vos moyens d'encaissement pour les afficher à vos patients."], link=f"{base}/encaissement", relance=True)
        await db.doctors.update_one({"id": d["id"]}, {"$set": {"payout_reminder_at": now.isoformat()}, "$inc": {"payout_reminders": 1}})
        n += 1
    return n
