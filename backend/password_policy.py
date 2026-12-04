"""Politique de mot de passe fort (inscription, réinitialisation)."""
import re

from fastapi import HTTPException

STRONG_RE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$")
MESSAGE = ("Mot de passe trop faible : 8 caractères minimum, avec au moins une majuscule, "
           "une minuscule, un chiffre et un caractère spécial.")


def check_password(password: str) -> None:
    if not STRONG_RE.match(password or ""):
        raise HTTPException(status_code=400, detail=MESSAGE)
