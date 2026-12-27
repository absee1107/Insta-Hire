"""Best-effort GCS state sync so ephemeral Cloud Run containers retain the active Master Resume."""

from __future__ import annotations

import json
import logging
import urllib.parse
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import FactsLedger, Resume
from app.services.facts_ledger import copy_base_resume_to_master, write_master_ledger_file
from app.services.resume_parser import (
    ALLOWED_RESUME_EXTENSIONS,
    extract_resume_text,
    parse_resume_to_ledger,
)
from app.utils.hashing import sha256_bytes
from app.utils.time_ist import format_ist, utc_now, utc_now_iso

logger = logging.getLogger(__name__)

_META_OBJECT = "master_resume/latest.json"
_BIN_OBJECT = "master_resume/latest.bin"
_GMAIL_TOKEN_OBJECT = "secrets/gmail_token.json"


def sync_gmail_token_to_gcs(
    settings: Settings,
    token_path: Path,
    *,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> bool:
    """Upload authorized gmail_token.json to private GCS bucket (non-fatal)."""
    bucket = settings.gcs_state_bucket.strip()
    if not bucket or not token_path.is_file():
        return False
    resolved_token = token or _get_gcp_access_token()
    if not resolved_token:
        return False
    encoded_name = urllib.parse.quote(_GMAIL_TOKEN_OBJECT, safe="")
    url = (
        f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o"
        f"?uploadType=media&name={encoded_name}"
    )
    try:
        with httpx.Client(timeout=20.0, transport=transport) as client:
            resp = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {resolved_token}",
                    "Content-Type": "application/json",
                },
                content=token_path.read_bytes(),
            )
            resp.raise_for_status()
        logger.info("Synced gmail_token.json to gs://%s", bucket)
        return True
    except Exception as exc:
        logger.warning("Failed syncing gmail_token.json to gs://%s: %s", bucket, exc)
        return False


def bootstrap_gmail_token_from_gcs(
    settings: Settings,
    *,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> bool:
    """Restore gmail_token.json from private GCS bucket if not present locally."""
    bucket = settings.gcs_state_bucket.strip()
    if not bucket:
        return False
    resolved_token = token or _get_gcp_access_token()
    if not resolved_token:
        return False
    url = (
        f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/"
        f"{urllib.parse.quote(_GMAIL_TOKEN_OBJECT, safe='')}?alt=media"
    )
    try:
        with httpx.Client(timeout=20.0, transport=transport) as client:
            resp = client.get(url, headers={"Authorization": f"Bearer {resolved_token}"})
            if resp.status_code == 404 or not resp.content:
                return False
            resp.raise_for_status()
            target_path = settings.data_dir / "secrets" / "gmail_token.json"
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(resp.content)
        logger.info("Restored gmail_token.json from gs://%s to %s", bucket, target_path)
        return True
    except Exception as exc:
        logger.warning("Failed restoring gmail_token.json from gs://%s: %s", bucket, exc)
        return False


def _get_gcp_access_token() -> str | None:
    """Obtain an OAuth2 access token from Application Default Credentials."""
    try:
        import google.auth
        from google.auth.transport.requests import Request as GoogleAuthRequest

        creds, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/devstorage.read_write"]
        )
        if creds and not creds.valid:
            creds.refresh(GoogleAuthRequest())
        return creds.token if creds and creds.token else None
    except Exception as exc:
        logger.debug("GCP ADC token unavailable for GCS state sync: %s", exc)
        return None


def sync_master_resume_to_gcs(
    settings: Settings,
    file_path: Path,
    original_filename: str,
    *,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> bool:
    """Upload the active Master Resume binary + filename metadata to GCS (non-fatal)."""
    bucket = settings.gcs_state_bucket.strip()
    if not bucket or not file_path.is_file():
        return False

    resolved_token = token or _get_gcp_access_token()
    if not resolved_token:
        return False

    headers_auth = {"Authorization": f"Bearer {resolved_token}"}
    meta_bytes = json.dumps({"filename": original_filename or file_path.name}).encode("utf-8")
    bin_bytes = file_path.read_bytes()

    try:
        with httpx.Client(timeout=20.0, transport=transport) as client:
            for obj_name, payload, content_type in (
                (_BIN_OBJECT, bin_bytes, "application/octet-stream"),
                (_META_OBJECT, meta_bytes, "application/json"),
            ):
                encoded_name = urllib.parse.quote(obj_name, safe="")
                url = (
                    f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o"
                    f"?uploadType=media&name={encoded_name}"
                )
                resp = client.post(
                    url,
                    headers={**headers_auth, "Content-Type": content_type},
                    content=payload,
                )
                resp.raise_for_status()
        logger.info("Synced active Master Resume (%s) to gs://%s", file_path.name, bucket)
        return True
    except Exception as exc:
        logger.warning("Failed to sync Master Resume to gs://%s: %s", bucket, exc)
        return False


def bootstrap_master_resume_from_gcs(
    db: Session,
    settings: Settings,
    *,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> bool:
    """Download Master Resume from GCS and populate DB if no Resume exists yet."""
    bucket = settings.gcs_state_bucket.strip()
    if not bucket:
        return False

    existing = db.execute(select(Resume.id).limit(1)).scalar_one_or_none()
    if existing is not None:
        return False

    resolved_token = token or _get_gcp_access_token()
    if not resolved_token:
        return False

    headers = {"Authorization": f"Bearer {resolved_token}"}
    try:
        with httpx.Client(timeout=20.0, transport=transport) as client:
            meta_url = (
                f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/"
                f"{urllib.parse.quote(_META_OBJECT, safe='')}?alt=media"
            )
            meta_resp = client.get(meta_url, headers=headers)
            if meta_resp.status_code == 404:
                return False
            meta_resp.raise_for_status()
            meta = meta_resp.json()
            filename = str(meta.get("filename") or "Base_Resume.pdf")

            bin_url = (
                f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/"
                f"{urllib.parse.quote(_BIN_OBJECT, safe='')}?alt=media"
            )
            bin_resp = client.get(bin_url, headers=headers)
            if bin_resp.status_code == 404 or not bin_resp.content:
                return False
            bin_resp.raise_for_status()
            content = bin_resp.content
    except Exception as exc:
        logger.warning("Failed bootstrapping Master Resume from gs://%s: %s", bucket, exc)
        return False

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        ext = ".pdf"

    date_stamp = format_ist(utc_now(), "%Y%m%d")
    master_path = copy_base_resume_to_master(settings.data_dir, content, date_stamp, ext)

    raw_text = extract_resume_text(master_path)
    ledger = parse_resume_to_ledger(raw_text)
    file_hash = sha256_bytes(content)

    resume = Resume(
        file_path=str(master_path),
        sha256=file_hash,
        parsed_json={"raw_text_length": len(raw_text), "materially_changed": False},
        uploaded_at=utc_now_iso(),
        is_active=True,
    )
    db.add(resume)
    db.flush()

    ledger_row = FactsLedger(
        resume_id=resume.id,
        ledger_json=ledger,
        version=1,
    )
    db.add(ledger_row)
    db.commit()
    write_master_ledger_file(settings.data_dir, ledger)
    logger.info("Bootstrapped active Master Resume (%s) from gs://%s", master_path.name, bucket)
    return True
