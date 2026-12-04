"""API IA : état côté médecin, et console admin (réglages, quotas, activation, suivi)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import require_roles
from ai_control import doctor_state, get_settings, month_key, KINDS, FEATURES
from trusted_device import assert_step_up

router = APIRouter(prefix="/api/ai", tags=["ai"])
admin_router = APIRouter(prefix="/api/admin/ai", tags=["admin-ai"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/me")
async def me(user: dict = Depends(require_roles("doctor"))):
    st = await doctor_state(user)
    st.pop("doctor_id", None)
    return st if st["available"] else {"available": False}


@router.post("/accept-terms")
async def accept_terms(user: dict = Depends(require_roles("doctor"))):
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"ai_terms_accepted_at": _now()}})
    return {"terms_accepted": True}


async def _log(admin: dict, action: str, doctor: dict | None = None, details: dict | None = None):
    await db.ai_settings_log.insert_one({"at": _now(), "admin": admin.get("email"), "action": action,
                                         "doctor_id": doctor.get("id") if doctor else None,
                                         "doctor_name": doctor.get("name") if doctor else None, "details": details or {}})


def _stepped(user: dict = Depends(require_roles("admin"))) -> dict:
    assert_step_up(user)
    return user


@admin_router.get("/settings")
async def settings(user: dict = Depends(require_roles("admin"))):
    return {**await get_settings(), "feature_labels": FEATURES, "kinds": KINDS}


class SettingsIn(BaseModel):
    enabled: bool
    default_quota: int = Field(ge=1, le=100000)


@admin_router.put("/settings")
async def save_settings(body: SettingsIn, user: dict = Depends(_stepped)):
    before = await get_settings()
    await db.ai_settings.update_one({"_id": "global"}, {"$set": body.model_dump()}, upsert=True)
    await _log(user, "settings", None, {"enabled": [before["enabled"], body.enabled], "default_quota": [before["default_quota"], body.default_quota]})
    return await get_settings()


@admin_router.get("/doctors")
async def doctors(ai: str = "", user: dict = Depends(require_roles("admin"))):
    s = await get_settings()
    q = {"ai.enabled": True} if ai == "on" else {"ai.enabled": {"$ne": True}} if ai == "off" else {}
    docs = await db.doctors.find(q, {"_id": 0, "id": 1, "name": 1, "specialty": 1, "user_id": 1, "ai": 1}).sort("name", 1).to_list(2000)
    usage = {u["_id"]: u["n"] for u in await db.ai_usage.aggregate([{"$match": {"month": month_key()}},
                                                                   {"$group": {"_id": "$doctor_id", "n": {"$sum": 1}}}]).to_list(5000)}
    return {"items": [{"id": d["id"], "name": d.get("name"), "specialty": d.get("specialty"),
                       "ai_enabled": bool((d.get("ai") or {}).get("enabled")), "enabled_at": (d.get("ai") or {}).get("enabled_at"),
                       "custom_quota": (d.get("ai") or {}).get("quota"),
                       "quota": (d.get("ai") or {}).get("quota") if (d.get("ai") or {}).get("quota") is not None else s["default_quota"], "used_month": usage.get(d["id"], 0)} for d in docs]}


class DoctorAiIn(BaseModel):
    enabled: bool | None = None
    quota: int | None = Field(default=None, ge=0, le=100000)


async def _set_doctor(admin: dict, doctor_id: str, enabled: bool | None, quota: int | None, set_quota: bool):
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "id": 1, "name": 1, "ai": 1})
    if not d:
        raise HTTPException(404, "Médecin introuvable")
    upd = {}
    if enabled is not None and enabled != bool((d.get("ai") or {}).get("enabled")):
        upd.update({"ai.enabled": enabled, "ai.enabled_at" if enabled else "ai.disabled_at": _now()})
        await _log(admin, "enable" if enabled else "disable", d)
    if set_quota:
        upd["ai.quota"] = quota
        await _log(admin, "quota", d, {"quota": "par défaut" if quota is None else quota})
    if upd:
        await db.doctors.update_one({"id": doctor_id}, {"$set": upd})
    return bool(upd)


@admin_router.put("/doctors/{doctor_id}")
async def set_doctor(doctor_id: str, body: DoctorAiIn, user: dict = Depends(_stepped)):
    await _set_doctor(user, doctor_id, body.enabled, body.quota, "quota" in body.model_fields_set)
    return {"ok": True}


class BulkIn(BaseModel):
    doctor_ids: list[str] = Field(min_length=1, max_length=500)
    enabled: bool


@admin_router.post("/doctors/bulk")
async def bulk(body: BulkIn, user: dict = Depends(_stepped)):
    n = 0
    for did in body.doctor_ids:
        n += await _set_doctor(user, did, body.enabled, None, False)
    return {"updated": n}


@admin_router.get("/stats")
async def stats(user: dict = Depends(require_roles("admin"))):
    s = await get_settings()
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    by_day = await db.ai_usage.aggregate([{"$match": {"day": {"$gte": since}}}, {"$group": {"_id": "$day", "n": {"$sum": 1}}},
                                          {"$sort": {"_id": 1}}]).to_list(40)
    by_month = await db.ai_usage.aggregate([{"$group": {"_id": "$month", "n": {"$sum": 1}, "credits": {"$sum": "$est_credits"}}},
                                            {"$sort": {"_id": -1}}, {"$limit": 12}]).to_list(12)
    by_doctor = await db.ai_usage.aggregate([{"$match": {"month": month_key()}},
                                             {"$group": {"_id": "$doctor_name", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]).to_list(500)
    month_total = sum(d["n"] for d in by_doctor)
    return {"today": next((d["n"] for d in by_day if d["_id"] == datetime.now(timezone.utc).strftime("%Y-%m-%d")), 0),
            "month_total": month_total, "est_credits_month": round(month_total * s["credits_per_document"], 2),
            "by_day": [{"day": d["_id"], "n": d["n"]} for d in by_day],
            "by_month": [{"month": d["_id"], "n": d["n"], "credits": round(d["credits"], 2)} for d in by_month],
            "by_doctor": [{"doctor_name": d["_id"], "n": d["n"]} for d in by_doctor]}


@admin_router.get("/activity")
async def activity(user: dict = Depends(require_roles("admin"))):
    items = await db.ai_usage.find({}, {"_id": 0, "at": 1, "doctor_name": 1, "kind": 1}).sort("at", -1).to_list(200)
    return {"items": [{**i, "kind_label": KINDS.get(i["kind"], i["kind"])} for i in items]}


@admin_router.get("/settings-log")
async def settings_log(user: dict = Depends(require_roles("admin"))):
    return {"items": await db.ai_settings_log.find({}, {"_id": 0}).sort("at", -1).to_list(200)}
