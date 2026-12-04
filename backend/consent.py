"""Accord du patient pour l'accès au dossier complet, donné à la prise de rendez-vous (en ligne ou oral au secrétariat)."""
import os
from datetime import datetime, timezone

from database import db

SKIP = ("CANCELLED", "RESCHEDULED")
LABEL = {"appointment": "rendez-vous", "oral": "accord oral"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def has_record(pid: str) -> bool:
    for c in ("consultations", "prescriptions", "patient_documents"):
        if await db[c].find_one({"patient_id": pid}, {"_id": 1}):
            return True
    return False


async def consent_state(pid: str, did: str) -> dict:
    sh = await db.record_shares.find_one({"patient_id": pid, "doctor_id": did}, {"_id": 0, "active": 1})
    access = bool(sh and sh.get("active"))
    rec = await has_record(pid)
    return {"has_record": rec, "has_access": access, "show": not access, "default_checked": True}


def consent_entry(kind: str, user: dict) -> dict:
    return {"kind": kind, "by_id": str(user["_id"]), "by_name": user.get("name"), "by_role": user.get("role"), "at": _now()}


async def open_access(pid: str, did: str, kind: str, when: str) -> None:
    """Ouvre l'accès complet, l'inscrit dans l'historique du patient et le prévient par e-mail (sans contenu médical)."""
    from mailer import deliver, user_by_id
    from patient_notify import title_name, dmy
    reason = f"{LABEL[kind]} du {dmy(when)[:5]}" if kind == "appointment" else LABEL[kind]
    from datetime import timedelta
    exp = (datetime.now(timezone.utc) + timedelta(days=182)).isoformat()
    await db.record_shares.update_one({"patient_id": pid, "doctor_id": did},
                                      {"$set": {"active": True, "basis": kind, "reason": reason, "created_at": _now(), "expires_at": exp}, "$unset": {"revoked_at": ""}},
                                      upsert=True)
    d = await db.doctors.find_one({"id": did}, {"_id": 0, "name": 1, "user_id": 1})
    name = title_name((d or {}).get("name") or "votre médecin")
    await db.record_access_log.insert_one({"patient_id": pid, "doctor_user_id": (d or {}).get("user_id"), "doctor_name": (d or {}).get("name"),
                                           "basis": kind, "what": "Accès complet ouvert", "reason": reason, "at": _now()})
    base = os.environ["FRONTEND_URL"].rstrip("/")
    await deliver(await user_by_id(pid), "info", "Accès à votre dossier",
                  [f"Le {name} a accès à votre dossier pour votre rendez-vous du {dmy(when)}.", "Vous pouvez gérer les accès dans votre espace."],
                  link=f"{base}/patient", link_label="Gérer les accès")


async def apply_consents(pid: str, did: str) -> None:
    """Le jour du rendez-vous (ou après), un accord non encore appliqué ouvre l'accès. Un rendez-vous annulé n'ouvre rien."""
    today = datetime.now(timezone.utc).date().isoformat()
    a = await db.appointments.find_one({"patient_id": pid, "doctor_id": did, "record_consent": {"$exists": True},
                                        "record_consent.applied": {"$ne": True}, "status": {"$nin": list(SKIP)}, "date": {"$lte": today}},
                                       {"_id": 0, "id": 1, "date": 1, "record_consent": 1})
    if not a:
        return
    res = await db.appointments.update_one({"id": a["id"], "record_consent.applied": {"$ne": True}}, {"$set": {"record_consent.applied": True}})
    if res.modified_count:
        await open_access(pid, did, a["record_consent"]["kind"], a["date"])
