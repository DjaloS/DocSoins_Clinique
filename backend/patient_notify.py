"""Notifications patients et secrétariat (e-mail + application via mailer.deliver). Les SMS seront rebranchés dans mailer."""
import os
import logging
from datetime import datetime, timezone


from database import db
from mailer import deliver, user_by_phone, user_by_id

logger = logging.getLogger(__name__)


def _mode(appt: dict) -> str:
    return "téléconsultation vidéo" if appt.get("mode") == "VIDEO" else "au cabinet"


def title_name(n: str | None) -> str:
    """« Dr. AMINATA DIALLO » → « Dr Aminata Diallo »."""
    if not n or n.strip().lower() == "votre médecin":
        return "votre médecin"
    words = n.replace("Dr.", "Dr").split()
    out = ["-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")) for w in words]
    name = " ".join(out)
    return name


def dmy(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else iso


def hfr(t: str) -> str:
    """09:00 devient 9 h 00."""
    return f"{int(t[:2])} h {t[3:5]}" if t and len(t) >= 5 else t


async def _address(appt: dict) -> str:
    d = await db.doctors.find_one({"id": appt.get("doctor_id")}, {"_id": 0, "clinic_name": 1, "district": 1, "address": 1})
    return ", ".join(filter(None, [(d or {}).get("clinic_name"), (d or {}).get("address"), (d or {}).get("district")])) or "au cabinet"


async def _secretariat_phones(doctor_id: str) -> list[str]:
    d = await db.doctors.find_one({"id": doctor_id}, {"_id": 0, "clinic_id": 1})
    if not d or not d.get("clinic_id"):
        return []
    secs = await db.users.find({"role": "secretary", "clinic_id": d["clinic_id"], "phone": {"$nin": [None, ""]}}, {"phone": 1}).to_list(20)
    return list(dict.fromkeys(s["phone"] for s in secs))


async def _sms(to: str | None, body: str, tpl: str | None = None, variables: list[str] | None = None, kind: str = "info") -> str:
    """Compatibilité : l'ancien envoi SMS par numéro devient un e-mail + notification au compte de ce numéro."""
    user = await user_by_phone(to)
    return await deliver(user, kind, "Information DocSoins", [body]) if user else "skipped"


async def _patient_sms(appt: dict, body: str, tpl: str | None = None, kind: str = "appointment") -> str:
    patient = await user_by_id(appt.get("patient_id"))
    base = os.environ.get("FRONTEND_URL", "").rstrip("/")
    token = appt.get("_manage_token")
    link, label = (f"{base}/rdv/{token}", "Gérer ou annuler mon rendez-vous") if token else (f"{base}/patient", "Voir mes rendez-vous")
    status = await deliver(patient, kind, "Votre rendez-vous" if kind != "reminder" else "Rappel de rendez-vous",
                           [body, f"Lieu : {await _address(appt)}.",
                            "Annulation gratuite à tout moment avant l'heure du rendez-vous, déplacement possible jusqu'à 48 h avant, depuis « Mes rendez-vous »."],
                           link=link, link_label=label)
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"notif_status": status, "notif_at": datetime.now(timezone.utc).isoformat()}})
    return status


async def sms_payment_confirmed(appt: dict) -> str:
    body = (f"Rendez-vous confirmé avec {title_name(appt.get('doctor_name') or 'votre médecin')} le {dmy(appt['date'])} à {hfr(appt['start_time'])} ({_mode(appt)}). "
            "Paiement en espèces au cabinet.")
    status = await _patient_sms(appt, body)
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"last_notification": {"email": status, "kind": "confirmed"}}})
    return status


async def sms_moved(appt: dict) -> dict:
    patient = await _patient_sms(appt, f"Votre rendez-vous avec {title_name(appt.get('doctor_name') or 'votre médecin')} est déplacé au {dmy(appt['date'])} à {hfr(appt['start_time'])} ({_mode(appt)}).")
    alert = f"Reprogrammation : {title_name(appt['patient_name'])}, rendez-vous {title_name(appt.get('doctor_name') or 'votre médecin')} déplacé au {dmy(appt['date'])} à {hfr(appt['start_time'])}."
    staff = [await _sms(p, alert) for p in await _secretariat_phones(appt["doctor_id"])]
    res = {"email": patient, "secretariat": staff, "kind": "moved"}
    await db.appointments.update_one({"id": appt["id"]}, {"$set": {"last_notification": res}})
    return res


async def sms_reminder(appt: dict) -> str:
    return await _patient_sms(appt, f"Rappel : rendez-vous demain avec {appt['doctor_name']} à {hfr(appt['start_time'])} ({_mode(appt)}). "
                                    "En cas d'empêchement, prévenez le cabinet.", kind="reminder")


async def cancelled_by_cabinet(appt: dict, reason: str) -> str:
    """Annulation par le médecin ou le secrétariat : le patient est prévenu et peut choisir un autre créneau."""
    base = os.environ.get("FRONTEND_URL", "").rstrip("/")
    name = title_name(appt.get("doctor_name") or "votre médecin")
    return await deliver(await user_by_id(appt.get("patient_id")), "appointment", "Rendez-vous annulé",
                         [f"Votre rendez-vous avec {name} du {dmy(appt['date'])} à {hfr(appt['start_time'])} est annulé par le cabinet.",
                          f"Motif : {reason.lower()}.", "Nous vous prions de nous excuser."],
                         link=f"{base}/medecin/{appt['doctor_id']}", link_label="Choisir un autre créneau")


async def closure_notice(appt: dict) -> str:
    """Fermeture exceptionnelle : le patient est invité à choisir un autre créneau (aucune information médicale)."""
    base = os.environ.get("FRONTEND_URL", "").rstrip("/")
    from routers.rebook import issue_token
    tok = await issue_token(appt)
    name = title_name(appt.get("doctor_name") or "votre médecin")
    lines = [f"{name} ne consulte pas le {dmy(appt['date'])}.",
             f"Votre rendez-vous de {hfr(appt['start_time'])} est à déplacer. Choisissez un nouveau créneau."]
    return await deliver(await user_by_id(appt.get("patient_id")), "appointment", "Rendez-vous à déplacer", lines,
                         link=f"{base}/c/{tok}", link_label="Choisir un nouveau créneau")


async def cancelled_by_patient(appt: dict) -> None:
    """Annulation par le patient : le médecin et le secrétariat sont prévenus (sans contenu médical)."""
    d = await db.doctors.find_one({"id": appt["doctor_id"]}, {"_id": 0, "user_id": 1, "clinic_id": 1})
    users = [await user_by_id((d or {}).get("user_id"))]
    if d and d.get("clinic_id"):
        users += await db.users.find({"role": "secretary", "clinic_id": d["clinic_id"]}).to_list(20)
    line = f"{title_name(appt['patient_name'])} a annulé son rendez-vous du {dmy(appt['date'])} à {hfr(appt['start_time'])}. Le créneau est de nouveau libre."
    for u in filter(None, users):
        await deliver(u, "appointment", "Rendez-vous annulé par le patient", [line])


async def sms_waitlist(patient: dict, doctor_name: str, slot: dict) -> str:
    base = os.environ.get("FRONTEND_URL", "").rstrip("/")
    full = await user_by_id(str(patient.get("_id") or "")) or patient
    return await deliver(full, "waitlist", "Un créneau s'est libéré",
                         [f"Un créneau s'est libéré chez {doctor_name} le {slot['date']} à {hfr(slot['start_time'])}."],
                         link=f"{base}/medecin/{slot['doctor_id']}?slot={slot['id']}", link_label="Réserver ce créneau")
