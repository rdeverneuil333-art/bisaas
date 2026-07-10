from __future__ import annotations

import json
from typing import Any, Dict

from cryptography.fernet import Fernet

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    return Fernet(settings.ENCRYPTION_KEY.encode("utf-8"))


def encrypt_json(value: Dict[str, Any]) -> str:
    payload = json.dumps(value, separators=(",", ":")).encode("utf-8")
    return _get_fernet().encrypt(payload).decode("utf-8")


def decrypt_json(encrypted: str) -> Dict[str, Any]:
    payload = _get_fernet().decrypt(encrypted.encode("utf-8"))
    return json.loads(payload.decode("utf-8"))

