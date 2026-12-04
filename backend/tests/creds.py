"""Identifiants de test lus depuis backend/.env (jamais en dur)."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
SEED_PASSWORD = os.environ["SEED_USER_PASSWORD"]


def random_strong_password() -> str:
    return f"Tt{secrets.token_hex(6)}!9"
