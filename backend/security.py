"""Module Sécurité : chiffrement au repos AES-256-GCM.

Utilisé pour chiffrer les champs sensibles du Dossier Médical Partagé (DMP)
et des ordonnances. La clé (32 octets) est injectée via DMP_ENCRYPTION_KEY
(64 caractères hexadécimaux) et ne doit jamais être codée en dur.
"""
import os
import json
from base64 import b64encode, b64decode
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12  # 96 bits, recommandé pour GCM


def _get_key() -> bytes:
    key_hex = os.environ["DMP_ENCRYPTION_KEY"]
    key = bytes.fromhex(key_hex)
    if len(key) != 32:
        raise ValueError("DMP_ENCRYPTION_KEY doit faire 32 octets (64 caractères hex) pour AES-256.")
    return key


def encrypt_data(plaintext: Optional[str]) -> Optional[str]:
    """Chiffre une chaîne en AES-256-GCM. Retourne base64(nonce || ciphertext || tag)."""
    if plaintext is None:
        return None
    aesgcm = AESGCM(_get_key())
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    return b64encode(nonce + ciphertext).decode("utf-8")


def decrypt_data(token: Optional[str]) -> Optional[str]:
    """Déchiffre une valeur produite par encrypt_data."""
    if token is None:
        return None
    raw = b64decode(token)
    nonce, ciphertext = raw[:NONCE_SIZE], raw[NONCE_SIZE:]
    aesgcm = AESGCM(_get_key())
    return aesgcm.decrypt(nonce, ciphertext, None).decode("utf-8")


def encrypt_bytes(data: bytes) -> bytes:
    """Chiffre un fichier (photo médicale) en AES-256-GCM : nonce || ciphertext || tag."""
    nonce = os.urandom(NONCE_SIZE)
    return nonce + AESGCM(_get_key()).encrypt(nonce, data, None)


def decrypt_bytes(raw: bytes) -> bytes:
    return AESGCM(_get_key()).decrypt(raw[:NONCE_SIZE], raw[NONCE_SIZE:], None)


def encrypt_json(obj) -> Optional[str]:
    """Chiffre une structure Python (dict/list) sérialisée en JSON."""
    if obj is None:
        return None
    return encrypt_data(json.dumps(obj, ensure_ascii=False))


def decrypt_json(token: Optional[str]):
    """Déchiffre et désérialise une structure JSON chiffrée."""
    if token is None:
        return None
    return json.loads(decrypt_data(token))
