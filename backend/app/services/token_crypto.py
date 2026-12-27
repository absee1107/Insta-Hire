"""Symmetric Fernet encryption for OAuth email tokens stored in SQLite (Task 32)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


def _derive_fernet_key(secret: str) -> bytes:
    """Derive a deterministic 32-byte URL-safe base64 Fernet key from TOKEN_ENCRYPTION_KEY or API_KEY."""
    source = os.environ.get("TOKEN_ENCRYPTION_KEY", "").strip() or secret.strip()
    if not source:
        raise ValueError("Encryption secret is required to protect OAuth tokens.")
    digest = hashlib.sha256(source.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_token_payload(payload: dict[str, Any], secret: str) -> str:
    """Encrypt a JSON-serializable OAuth token dict to a Fernet ciphertext string."""
    fernet = Fernet(_derive_fernet_key(secret))
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return fernet.encrypt(raw).decode("ascii")


def decrypt_token_payload(ciphertext: str, secret: str) -> dict[str, Any]:
    """Decrypt a Fernet ciphertext string back into the OAuth token dict."""
    if not ciphertext.strip():
        return {}
    fernet = Fernet(_derive_fernet_key(secret))
    try:
        raw = fernet.decrypt(ciphertext.encode("ascii"))
    except (InvalidToken, ValueError) as exc:
        raise ValueError("Stored OAuth token could not be decrypted; reconnect Gmail.") from exc
    data = json.loads(raw.decode("utf-8"))
    return data if isinstance(data, dict) else {}
