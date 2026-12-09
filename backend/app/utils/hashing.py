"""Hashing and deterministic deduplication key helpers."""

import hashlib
import re
from pathlib import Path

_WHITESPACE_RE = re.compile(r"\s+")


def sha256_bytes(data: bytes) -> str:
    """Return hex SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    """Return hex SHA-256 digest of UTF-8 normalized text."""
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    """Compute hex SHA-256 digest of a file in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_key_part(value: str) -> str:
    """Lowercase and collapse whitespace for stable dedupe key components."""
    return _WHITESPACE_RE.sub(" ", value.strip().lower())


def job_dedupe_key(company: str, title: str, location: str) -> str:
    """Compute canonical hash(company + title + location) dedupe key."""
    joined = "|".join(
        [
            normalize_key_part(company),
            normalize_key_part(title),
            normalize_key_part(location),
        ]
    )
    return sha256_text(joined)
