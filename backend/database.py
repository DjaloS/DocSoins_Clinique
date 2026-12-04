"""Connexion MongoDB partagée et utilitaires ObjectId (Kénèya Santé Guinée)."""
import os
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
from pydantic import BeforeValidator

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]


def _validate_objectid(v):
    if isinstance(v, ObjectId):
        return str(v)
    return v


# Type Pydantic qui coerce ObjectId -> str automatiquement.
PyObjectId = Annotated[str, BeforeValidator(_validate_objectid)]


def serialize_user(user: dict) -> dict:
    """Prépare un document user MongoDB pour la réponse API (sans secrets)."""
    if not user:
        return user
    user = dict(user)
    if "_id" in user:
        user["id"] = str(user.pop("_id"))
    user["has_password"] = bool(user.pop("password_hash", None))
    e = user.get("email") or ""
    user["has_email"] = bool(e) and not e.endswith("@sans-email.guidoc")
    if not user["has_email"] and user.get("login_phone"):
        user["email"] = None
    user.pop("token_version", None)
    for k in ("mfa_secret", "mfa_secret_pending", "mfa_last_counter", "mfa_backup_codes", "mfa_disable_code", "deletion_code", "email_add"):
        user.pop(k, None)
    from demo import DEMO_EMAILS, demo_enabled
    user["mfa_setup_required"] = (user.get("role") == "admin" and not user.get("mfa_enabled")
                                  and not (user.get("email") in DEMO_EMAILS and demo_enabled(None)))
    user.setdefault("notify_channel", "WHATSAPP")
    return user
