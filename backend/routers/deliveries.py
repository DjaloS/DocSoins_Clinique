"""Partie G : envoi au patient des documents signés d'une consultation terminée (lien sécurisé 7 jours + code)."""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, require_roles
from cabinet import assert_cabinet
from mailer import deliver, user_by_id
from settings_store import get_notif_settings

router = APIRouter(prefix="/api/deliveries", tags=["deliveries"])
LINK_DAYS = 7
LABELS = {"rx": "Ordonnance", "report": "Compte rendu", "certificate": "Certificat", "receipt": "Reçu"}
MEDICAL = {"rx", "report", "certificate"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


def _valid_email(e: str | None) -> bool:
    return bool(e) and "@" in e and not e.endswith(".local") and not e.endswith("@sans-email.guidoc")


async def _appt(appt_id: str, user: dict) -> dict:
    a = await db.appointments.find_one({"id": appt_id}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Rendez-vous introuvable")
    await assert_cabinet(user, a["doctor_id"])
    if user["role"] == "doctor":
        d = await db.doctors.find_one({"id": a["doctor_id"]}, {"user_id": 1})
        if not d or d.get("user_id") != str(user["_id"]):
            raise HTTPException(403, "Consultation d'un autre médecin")
    if a.get("status") != "COMPLETED":
        raise HTTPException(409, "La consultation n'est pas terminée")
    return a


async def _documents(a: dict, ids: set[str] | None = None) -> list[dict]:
    """Dernière version signée de chaque document de la consultation (ids = documents d'un envoi précédent)."""
    d = await db.doctors.find_one({"id": a["doctor_id"]}, {"user_id": 1}) or {}
    duid, pid, day = d.get("user_id"), a["patient_id"], a.get("date") or ""
    out = []
    # Uniquement les documents de CETTE consultation (liens de la consultation), jamais ceux d'un autre jour.
    c = None if ids else await db.consultations.find_one({"appointment_id": a["id"]}, {"_id": 0, "client_ref": 1, "rx_client_refs": 1})
    rx_q = {"id": {"$in": list(ids)}} if ids else {"$or": [{"appointment_id": a["id"]}, {"client_ref": {"$in": (c or {}).get("rx_client_refs") or ["-"]}}]}
    rx = await db.prescriptions.find_one({"patient_id": pid, "doctor_id": duid, "status": {"$ne": "CANCELLED"}, **rx_q},
                                         {"_id": 0, "id": 1, "code": 1, "version": 1, "superseded_by": 1}, sort=[("created_at", -1)])
    for _ in range(20):  # dernière version signée
        if not (rx and rx.get("superseded_by")):
            break
        nxt = await db.prescriptions.find_one({"id": rx["superseded_by"], "status": {"$ne": "CANCELLED"}}, {"_id": 0, "id": 1, "code": 1, "version": 1, "superseded_by": 1})
        if not nxt:
            break
        rx = nxt
    if rx:
        out.append({"type": "rx", "id": rx["id"], "label": f"Ordonnance (v{rx.get('version') or 1})", "detail": "signée", "card": f"Signée · {rx.get('code') or ''}".rstrip(" ·")})
    for kind, t in (("compte_rendu", "report"), ("certificat", "certificate")):
        if not ids and not c:
            continue
        rq = {"id": {"$in": list(ids)}} if ids else {"consult_ref": c.get("client_ref") or "-"}
        r = await db.medical_reports.find_one({"patient_id": pid, "doctor_user_id": duid, "kind": kind, "versions.0": {"$exists": True}, **rq},
                                              {"_id": 0, "id": 1, "versions": 1}, sort=[("created_at", 1)])
        if r:
            out.append({"type": t, "id": r["id"], "label": f"{LABELS[t]} (v{r['versions'][-1]['version']})", "detail": "signé", "card": "Signé"})
    inv = await db.invoices.find_one({"appointment_id": a["id"], "status": "SUCCESSFUL"}, {"_id": 0, "id": 1}, sort=[("created_at", -1)])
    rec = await db.receipts.find_one({"invoice_id": inv["id"]}, {"_id": 0}) if inv else None
    if rec:
        method = {"CASH": "espèces", "ORANGE_MONEY": "Orange Money", "MTN_MOMO": "MTN MoMo"}.get(rec.get("method"), rec.get("method"))
        amount = f"{rec['amount_gnf']:,} GNF".replace(",", " ")
        out.append({"type": "receipt", "id": rec["id"], "label": "Reçu", "detail": amount, "card": f"{amount} · {method}"})
    return out


async def _channels(patient: dict | None) -> list[dict]:
    n = (await get_notif_settings())["channels"]
    email = (patient or {}).get("email")
    ch = [{"id": "portal", "label": "Espace patient", "available": True, "detail": "Toujours disponible"},
          {"id": "email", "label": "E-mail", "available": _valid_email(email),
           "detail": (email[:12] + "…") if _valid_email(email) else "Pas d'adresse e-mail"}]
    for cid, label in (("whatsapp", "WhatsApp"), ("sms", "SMS")):
        if not n[cid]["enabled"]:
            ch.append({"id": cid, "label": label, "available": False, "detail": "Non activé"})
        elif not (patient or {}).get(f"{cid}_consent"):
            ch.append({"id": cid, "label": label, "available": False, "detail": "Pas de consentement du patient"})
        elif not (patient or {}).get("phone"):
            ch.append({"id": cid, "label": label, "available": False, "detail": "Pas de téléphone"})
        else:
            ch.append({"id": cid, "label": label, "available": True, "detail": "Activé"})
    return ch


def _allowed(user: dict, docs: list[dict]) -> list[dict]:
    return docs if user["role"] != "secretary" else [x for x in docs if x["type"] == "receipt"]


def _public(dl: dict, doctor: bool) -> dict:
    out = {k: dl.get(k) for k in ("id", "appointment_id", "documents", "channels", "sent_at", "sent_by_name", "resent_of")}
    if doctor:  # accusé d'ouverture : médecin uniquement (documents médicaux)
        exp = dl.get("expires_at")
        expired = bool(exp) and str(exp) < _now().isoformat()
        out.update({"opened_at": dl.get("opened_at"), "expires_at": exp,
                    "open_status": "opened" if dl.get("opened_at") else "expired" if expired else "not_opened"})
    return out


@router.get("/appointment/{appt_id}")
async def options(appt_id: str, user: dict = Depends(require_roles("doctor", "secretary"))):
    a = await _appt(appt_id, user)
    patient = await user_by_id(a["patient_id"])
    history = await db.deliveries.find({"appointment_id": appt_id}, {"_id": 0}).sort("sent_at", -1).to_list(50)
    c = await db.consultations.find_one({"appointment_id": appt_id}, {"_id": 0, "id": 1, "version": 1, "modified_at": 1})
    if user["role"] == "secretary":
        history = [h for h in history if all(x["type"] == "receipt" for x in h["documents"])]
    return {"documents": _allowed(user, await _documents(a)), "channels": await _channels(patient),
            "completed_at": a.get("completed_at"), "date": a.get("date"), "start_time": a.get("start_time"), "consultation": c if user["role"] == "doctor" else None, "history": [_public(h, user["role"] == "doctor") for h in history]}


class SendIn(BaseModel):
    documents: list[str] = Field(min_length=1, max_length=6)
    channels: list[str] = Field(min_length=1, max_length=4)


async def _send(a: dict, docs: list[dict], channels: list[str], user: dict, resent_of: str | None = None) -> dict:
    patient = await user_by_id(a["patient_id"])
    avail = {c["id"] for c in await _channels(patient) if c["available"]}
    if any(c not in avail for c in channels):
        raise HTTPException(400, "Canal indisponible pour ce patient")
    token, code = secrets.token_urlsafe(24), f"{secrets.randbelow(10**6):06d}"
    now = _now()
    link = f"{os.environ['FRONTEND_URL'].rstrip('/')}/d/{token}"
    names = ", ".join(LABELS[x["type"]].lower() for x in docs)
    lines = [f"{user.get('name') if user['role'] == 'doctor' else 'Le cabinet'} vous a envoyé : {names}.",
             f"Lien sécurisé valable {LINK_DAYS} jours. Code de vérification : {code}.", "Les documents sont aussi dans « Mes documents »."]
    results = []
    for ch in channels:
        if ch == "portal":
            body = " ".join(lines[:1] + lines[2:])
            q = {"user_id": a["patient_id"], "title": "Nouveau document disponible", "body": body, "read": False}
            if not (await db.notifications.update_one(q, {"$set": {"created_at": now.isoformat()}})).matched_count:
                await db.notifications.insert_one({"id": str(uuid.uuid4()), **q, "kind": "document", "link": "/patient?tab=prescriptions", "created_at": now.isoformat()})
            results.append({"channel": "portal", "status": "delivered", "at": now.isoformat()})
        elif ch == "email":
            st = await deliver(patient, "document", "Nouveau document disponible", lines, link=link, link_label="Voir mes documents", in_app=False)
            results.append({"channel": "email", "status": st, "at": now.isoformat()})
        else:
            results.append({"channel": ch, "status": "failed", "at": now.isoformat(), "error": "Fournisseur non branché"})
    for x in docs:
        await db.patient_documents.update_one({"patient_id": a["patient_id"], "type": x["type"], "ref_id": x["id"]},
                                              {"$set": {"label": x["label"], "detail": x.get("detail"), "doctor_name": a.get("doctor_name"), "sent_at": now.isoformat()},
                                               "$setOnInsert": {"id": str(uuid.uuid4())}}, upsert=True)
    dl = {"id": str(uuid.uuid4()), "appointment_id": a["id"], "patient_id": a["patient_id"], "doctor_id": a["doctor_id"],
          "documents": [{"type": x["type"], "id": x["id"], "label": x["label"]} for x in docs], "channels": results,
          "token_hash": _hash(token), "code_hash": _hash(code), "expires_at": (now + timedelta(days=LINK_DAYS)).isoformat(),
          "sent_at": now.isoformat(), "sent_by": str(user["_id"]), "sent_by_name": user.get("name"), "sent_by_role": user["role"],
          "opened_at": None, "attempts": 0, "resent_of": resent_of}
    await db.deliveries.insert_one(dict(dl))
    main = next((r for r in results if r["channel"] == "email"), results[0])
    await db.appointments.update_one({"id": a["id"]}, {"$set": {"last_delivery": main}})
    await db.audit_log.insert_one({"id": str(uuid.uuid4()), "at": now.isoformat(), "actor_id": str(user["_id"]), "action": "DOCUMENTS_SENT",
                                   "target_id": a["patient_id"], "details": f"{names} via {', '.join(channels)} (RDV {a['id']})"})
    return _public(dl, user["role"] == "doctor")


@router.post("/appointment/{appt_id}")
async def send(appt_id: str, body: SendIn, user: dict = Depends(require_roles("doctor", "secretary"))):
    a = await _appt(appt_id, user)
    available = {x["id"]: x for x in await _documents(a)}
    allowed = {x["id"] for x in _allowed(user, list(available.values()))}
    if any(d not in allowed for d in body.documents):
        raise HTTPException(403, "La secrétaire peut envoyer le reçu uniquement" if user["role"] == "secretary" else "Document indisponible")
    return await _send(a, [available[d] for d in body.documents], body.channels, user)


@router.post("/{delivery_id}/resend")
async def resend(delivery_id: str, user: dict = Depends(require_roles("doctor", "secretary"))):
    old = await db.deliveries.find_one({"id": delivery_id}, {"_id": 0})
    if not old:
        raise HTTPException(404, "Envoi introuvable")
    a = await _appt(old["appointment_id"], user)
    current = {x["type"]: x for x in await _documents(a, {x["id"] for x in old["documents"]})}  # mêmes documents, dernière version
    docs = [current[x["type"]] for x in old["documents"] if x["type"] in current]
    if user["role"] == "secretary" and any(x["type"] in MEDICAL for x in docs):
        raise HTTPException(403, "La secrétaire peut renvoyer le reçu uniquement")
    if not docs:
        raise HTTPException(409, "Plus aucun document signé à renvoyer")
    return await _send(a, docs, [c["channel"] for c in old["channels"]], user, resent_of=delivery_id)


@router.get("/mine")
async def mine(user: dict = Depends(require_roles("patient"))):
    return {"items": await db.patient_documents.find({"patient_id": str(user["_id"])}, {"_id": 0}).sort("sent_at", -1).to_list(200)}


class OpenIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/shared/{token}")
async def open_shared(token: str, body: OpenIn):
    """Lien envoyé au patient : code à 6 chiffres, 7 jours, 5 essais."""
    dl = await db.deliveries.find_one({"token_hash": _hash(token)})
    if not dl or dl["expires_at"] < _now().isoformat():
        raise HTTPException(410, "Lien expiré ou invalide. Demandez un nouvel envoi au cabinet.")
    if dl.get("attempts", 0) >= 5:
        raise HTTPException(429, "Trop d'essais. Demandez un nouvel envoi au cabinet.")
    if _hash(body.code) != dl["code_hash"]:
        await db.deliveries.update_one({"id": dl["id"]}, {"$inc": {"attempts": 1}})
        raise HTTPException(400, "Code de vérification incorrect")
    await db.deliveries.update_one({"id": dl["id"], "opened_at": None}, {"$set": {"opened_at": _now().isoformat()}})
    patient = await db.users.find_one({"_id": ObjectId(dl["patient_id"])})
    return {"documents": [await _payload(x, patient) for x in dl["documents"]]}


async def _payload(x: dict, patient: dict) -> dict:
    from routers import prescriptions, reports
    if x["type"] == "rx":
        data = await prescriptions.document(x["id"], patient)
    elif x["type"] == "receipt":
        data = await db.receipts.find_one({"id": x["id"]}, {"_id": 0})
    else:
        data = await reports.document(x["id"], patient)
    return {"type": x["type"], "label": x["label"], "data": data}


@router.get("/doc/{doc_type}/{ref_id}")
async def my_doc(doc_type: str, ref_id: str, user: dict = Depends(get_current_user)):
    if user["role"] != "patient" or not await db.patient_documents.find_one({"patient_id": str(user["_id"]), "type": doc_type, "ref_id": ref_id}):
        raise HTTPException(404, "Document introuvable")
    return await _payload({"type": doc_type, "id": ref_id, "label": LABELS.get(doc_type, "")}, user)
