"""Vérification anti-bot Cloudflare Turnstile et jeton Google Identity."""
import os

import httpx
from fastapi import HTTPException

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile(token: str | None, ip: str | None) -> None:
    if not token:
        raise HTTPException(400, "Vérification anti-bot requise")
    data = {"secret": os.environ["CLOUDFLARE_TURNSTILE_SECRET_KEY"], "response": token}
    if ip:
        data["remoteip"] = ip
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = (await client.post(SITEVERIFY_URL, data=data)).json()
    except Exception:
        raise HTTPException(503, "Service anti-bot indisponible, réessayez")
    if not res.get("success"):
        raise HTTPException(400, "Vérification anti-bot échouée, réessayez")


async def verify_google_access_token(access_token: str) -> dict:
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(503, "Connexion Google non configurée")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            info = await client.get("https://www.googleapis.com/oauth2/v3/tokeninfo", params={"access_token": access_token})
            if info.status_code != 200:
                raise HTTPException(401, "Jeton Google invalide")
            info = info.json()
            if client_id not in (info.get("aud"), info.get("azp")):
                raise HTTPException(401, "Jeton Google non émis pour DocSoins")
            if str(info.get("email_verified")).lower() != "true" or not info.get("email"):
                raise HTTPException(401, "E-mail Google non vérifié")
            profile = await client.get("https://www.googleapis.com/oauth2/v3/userinfo",
                                       headers={"Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Service Google indisponible, réessayez")
    extra = profile.json() if profile.status_code == 200 else {}
    picture = extra.get("picture") or ""
    return {"email": info["email"], "sub": info["sub"], "name": extra.get("name"),
            "picture": picture if picture.startswith("https://") else None}
