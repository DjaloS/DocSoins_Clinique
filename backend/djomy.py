"""Djomy (paiements Mobile Money Guinée), mode SIMULÉ tant que les identifiants sont absents."""
import hashlib
import hmac
import os
import re

import httpx
from fastapi import HTTPException

GN_PHONE = re.compile(r"^(?:00224|224)?(6\d{8})$")
METHODS = {"ORANGE_MONEY": "OM", "MTN_MOMO": "MOMO"}
# Paiement partagé Djomy (sous-marchands : versement direct au médecin), pas encore intégré.
# Tant que False : aucun paiement de consultation ne transite par DocSoins. Aucun transfert ni « payer quelqu'un ».
SUBMERCHANT_READY = False


def djomy_live() -> bool:
    return all(os.environ.get(k) for k in ("DJOMY_API_URL", "DJOMY_CLIENT_ID", "DJOMY_CLIENT_SECRET"))


def guinea_local(phone: str) -> str:
    """Numéro guinéen normalisé sur 9 chiffres (6XXXXXXXX), sinon 400."""
    m = GN_PHONE.match(re.sub(r"[\s().+-]", "", phone or ""))
    if not m:
        raise HTTPException(400, "Numéro guinéen invalide (format 6XX XX XX XX ou +224 6XX XX XX XX)")
    return m.group(1)


def api_key() -> str:
    """En-tête X-API-KEY : clientId:HMAC-SHA256(clientId, clientSecret)."""
    cid, secret = os.environ["DJOMY_CLIENT_ID"], os.environ["DJOMY_CLIENT_SECRET"]
    return f"{cid}:{hmac.new(secret.encode(), cid.encode(), hashlib.sha256).hexdigest()}"


def valid_webhook(raw: bytes, header: str) -> bool:
    version, _, supplied = (header or "").partition(":")
    if version != "v1" or not supplied:
        return False
    # Doc Djomy : le webhook est signé avec le clientSecret (sauf clé webhook distincte fournie par Djomy).
    secret = os.environ.get("DJOMY_WEBHOOK_SECRET") or os.environ["DJOMY_CLIENT_SECRET"]
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)


async def _request(method: str, path: str, payload: dict | None = None) -> dict:
    base = os.environ["DJOMY_API_URL"].rstrip("/")
    async with httpx.AsyncClient(timeout=30) as client:
        auth = await client.post(f"{base}/v1/auth", headers={"X-API-KEY": api_key()})
        if auth.is_error:
            raise HTTPException(502, f"Djomy : authentification refusée ({auth.status_code})")
        token = auth.json().get("data", {}).get("accessToken")
        r = await client.request(method, f"{base}{path}", json=payload,
                                 headers={"Authorization": f"Bearer {token}", "X-API-KEY": api_key()})
    body = r.json() if r.content else {}
    if r.is_error or not body.get("success", True):
        raise HTTPException(502, f"Djomy indisponible ({r.status_code})")
    return body.get("data", body)


async def direct_payment(amount_gnf: int, method: str, phone: str, reference: str) -> dict:
    """Caisse physique : Push USSD direct sur le téléphone du patient."""
    data = await _request("POST", "/v1/payments", {
        "paymentMethod": METHODS[method], "payerIdentifier": "00224" + phone, "amount": amount_gnf,
        "countryCode": "GN", "description": "Consultation DocSoins", "merchantPaymentReference": reference})
    if not data.get("transactionId"):
        raise HTTPException(502, "Réponse Djomy sans transactionId")
    return {"pay_id": data["transactionId"]}


async def payment_link(amount_gnf: int, reference: str, return_url: str, method: str = "ORANGE_MONEY") -> dict:
    """Lien de paiement sécurisé : téléconsultation (Mobile Money) ou carte Visa / Mastercard / PayCard."""
    allowed = os.environ["DJOMY_CARD_METHODS"].split(",") if method == "CARD" else ["OM", "MOMO"]
    data = await _request("POST", "/v1/links", {
        "countryCode": "GN", "amountToPay": amount_gnf, "linkName": "Consultation DocSoins",
        "usageType": "UNIQUE", "merchantReference": reference, "allowedPaymentMethods": allowed,
        "returnUrl": return_url, "cancelUrl": return_url})
    url = data.get("paymentPageUrl") or data.get("paymentUrl")
    if not url:
        raise HTTPException(502, "Réponse Djomy sans URL de paiement")
    return {"payment_url": url, "link_reference": data.get("paymentLinkReference")}


async def payment_details(transaction_id: str) -> dict:
    return await _request("GET", f"/v1/payments/{transaction_id}/status")


async def payment_status(transaction_id: str) -> str:
    return str((await payment_details(transaction_id)).get("status", "PENDING")).upper()
