"""WhatsApp Business (préparé, canal désactivé) : Meta Cloud API ou Twilio, modèles à faire approuver par Meta."""
import os

import httpx
from fastapi import HTTPException

# Modèles « utility » à soumettre à Meta : lien sécurisé uniquement, aucun contenu médical.
TEMPLATES = [
    {"name": "docsoins_ordonnance_disponible", "title": "Votre ordonnance est disponible", "category": "UTILITY", "language": "fr",
     "body": "Bonjour {{1}}, votre ordonnance du Dr {{2}} est disponible. Ouvrez-la avec ce lien sécurisé (valable 7 jours) : {{3}}. Code : {{4}}.",
     "example": ["Mariama", "Diallo", "https://docsoins.com/d/xxxx", "123456"]},
    {"name": "docsoins_rappel_rdv", "title": "Rappel de rendez-vous", "category": "UTILITY", "language": "fr",
     "body": "Bonjour {{1}}, rappel : rendez-vous avec le Dr {{2}} le {{3}} à {{4}}. Détails ou annulation : {{5}}.",
     "example": ["Mariama", "Diallo", "12/11", "09:30", "https://docsoins.com/patient"]},
    {"name": "docsoins_nouveau_document", "title": "Nouveau document disponible", "category": "UTILITY", "language": "fr",
     "body": "Bonjour {{1}}, un nouveau document de votre cabinet est disponible. Lien sécurisé (valable 7 jours) : {{2}}. Code : {{3}}.",
     "example": ["Mariama", "https://docsoins.com/d/xxxx", "123456"]},
]
SECRETS = {"meta": ["WHATSAPP_API_KEY"], "twilio": ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"]}


def configured(provider: str) -> bool:
    return bool(SECRETS.get(provider)) and all(os.environ.get(k) for k in SECRETS[provider])


def _e164(phone: str) -> str:
    d = "".join(c for c in phone if c.isdigit())
    if len(d) == 9:
        d = "224" + d
    return d


async def send_test(cfg: dict, to: str) -> dict:
    """Message de test : modèle « hello_world » (Meta) ou message simple (Twilio sandbox)."""
    provider = cfg.get("provider") or ""
    if not configured(provider):
        raise HTTPException(409, f"Ajoutez d'abord {', '.join(SECRETS.get(provider) or ['un fournisseur'])} dans les secrets")
    num = _e164(to)
    async with httpx.AsyncClient(timeout=20) as c:
        if provider == "meta":
            if not cfg.get("phone_number_id"):
                raise HTTPException(400, "Renseignez l'identifiant du numéro (Phone number ID)")
            r = await c.post(f"https://graph.facebook.com/v21.0/{cfg['phone_number_id']}/messages",
                             headers={"Authorization": f"Bearer {os.environ['WHATSAPP_API_KEY']}"},
                             json={"messaging_product": "whatsapp", "to": num, "type": "template",
                                   "template": {"name": "hello_world", "language": {"code": "en_US"}}})
        else:
            if not cfg.get("from_number"):
                raise HTTPException(400, "Renseignez le numéro expéditeur WhatsApp Twilio")
            sid = os.environ["TWILIO_ACCOUNT_SID"]
            r = await c.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", auth=(sid, os.environ["TWILIO_AUTH_TOKEN"]),
                             data={"From": f"whatsapp:+{_e164(cfg['from_number'])}", "To": f"whatsapp:+{num}", "Body": "Test DocSoins : WhatsApp fonctionne."})
    if r.status_code >= 300:
        raise HTTPException(502, f"Le fournisseur a refusé le test ({r.status_code})")
    return {"status": "sent", "to": f"+{num}"}
