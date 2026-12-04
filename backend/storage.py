"""Stockage objet Emergent (justificatifs ONMG des médecins)."""
import os
import logging

import requests

logger = logging.getLogger(__name__)

STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "guidoc"
_storage_key = None


def init_storage(force: bool = False) -> str:
    global _storage_key
    if _storage_key and not force:
        return _storage_key
    resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ["EMERGENT_LLM_KEY"]}, timeout=30)
    resp.raise_for_status()
    _storage_key = resp.json()["storage_key"]
    return _storage_key


def put_object(path: str, data: bytes, content_type: str) -> dict:
    for attempt in (0, 1):
        resp = requests.put(f"{STORAGE_URL}/objects/{path}",
                            headers={"X-Storage-Key": init_storage(force=attempt == 1), "Content-Type": content_type},
                            data=data, timeout=120)
        if resp.status_code != 404 or attempt == 1:
            resp.raise_for_status()
            return resp.json()


def get_object(path: str) -> tuple[bytes, str]:
    for attempt in (0, 1):
        resp = requests.get(f"{STORAGE_URL}/objects/{path}",
                            headers={"X-Storage-Key": init_storage(force=attempt == 1)}, timeout=60)
        if resp.status_code != 404 or attempt == 1:
            resp.raise_for_status()
            return resp.content, resp.headers.get("Content-Type", "application/octet-stream")
