"""Application configuration loaded from environment variables via pydantic-settings."""

from __future__ import annotations

import base64
import io
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _BACKEND_ROOT.parent
_DEFAULT_SECRETS_FILE = Path("/app/env/secrets.txt")
_logger = logging.getLogger(__name__)


def _mask_secret(secret: SecretStr | None) -> str:
    """Return a safe display mask without revealing any secret characters."""
    if secret is None:
        return "unset"
    value = secret.get_secret_value()
    return "configured" if value else "unset"


class Settings(BaseSettings):
    """Typed runtime settings for JobPilot backend."""

    model_config = SettingsConfigDict(
        env_file=(
            _REPO_ROOT / ".env",
            _BACKEND_ROOT / ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_env: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"
    tz: str = "Asia/Kolkata"
    api_key: SecretStr = Field(..., description="API key required for protected endpoints")
    dashboard_passcode: SecretStr = SecretStr("")
    frontend_origin: str = "http://localhost:5173"

    # Database
    database_url: str = "sqlite:///./data/jobpilot.db"

    # LLM / AI Providers (read exclusively from .env)
    llm_provider: Literal["gemini", "openrouter", "auto"] = "auto"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Search
    search_provider: str = ""
    search_api_key: SecretStr = SecretStr("")
    google_cse_cx: str = ""

    # Mail
    mail_provider: Literal["gmail", "imap", "outlook"] = "gmail"
    gmail_credentials_file: Path = Path("./secrets/gmail_credentials.json")
    gmail_token_file: Path = Path("./secrets/gmail_token.json")
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_pass: SecretStr = SecretStr("")
    mail_username: str = ""
    mail_password: SecretStr = SecretStr("")
    mail_from: str = ""
    mail_server: str = ""

    # GCP Cloud Deploy (Task 28)
    gcp_project_id: str = "project-5a8ddd45-8003-48cf-807"
    gcp_project_number: str = "650717918111"
    gcp_region: str = "asia-south1"
    gcp_run_job_name: str = "jobpilot-search-agent"
    gcp_scheduler_job_name: str = "jobpilot-search-daily"
    gcp_env_secret_name: str = ""
    gcs_state_bucket: str = ""
    env_secrets_file: Path = _DEFAULT_SECRETS_FILE

    # Behaviour
    send_mode: Literal["DRAFT_ONLY", "AUTO_SEND"] = "DRAFT_ONLY"
    max_jobs_per_run: int = Field(default=15, ge=1, le=100)
    max_emails_per_day: int = Field(default=10, ge=1, le=50)
    schedule_cron: str = "0 7 * * *"
    data_dir: Path = Path("./data")

    @field_validator("search_provider", mode="before")
    @classmethod
    def normalize_search_provider(cls, value: object) -> str:
        """Treat commented placeholder values (e.g. '# e.g. ...') as blank."""
        if value is None:
            return ""
        text = str(value).strip()
        return "" if text.startswith("#") else text

    @field_validator("llm_provider", mode="before")
    @classmethod
    def normalize_llm_provider(cls, value: object) -> str:
        """Allow blank LLM_PROVIDER= in .env and normalize case."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return "auto"
        return str(value).strip().lower()

    @field_validator("smtp_port", mode="before")
    @classmethod
    def default_smtp_port_on_blank(cls, value: object) -> object:
        """Allow blank SMTP_PORT= in .env when using Gmail OAuth."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return 587
        return value

    @field_validator("max_jobs_per_run", mode="before")
    @classmethod
    def default_max_jobs_on_blank(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return 15
        return value

    @field_validator("max_emails_per_day", mode="before")
    @classmethod
    def default_max_emails_on_blank(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return 10
        return value

    @field_validator("api_key")
    @classmethod
    def validate_api_key_present(cls, value: SecretStr) -> SecretStr:
        """Fail fast if API_KEY is missing or blank."""
        if not value.get_secret_value().strip():
            raise ValueError("API_KEY is required and cannot be blank")
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """Fail fast if DATABASE_URL is empty."""
        if not value.strip():
            raise ValueError("DATABASE_URL is required and cannot be blank")
        return value.strip()

    @property
    def logs_dir(self) -> Path:
        """Directory for structured rotating logs."""
        return self.data_dir / "logs"

    @property
    def backups_dir(self) -> Path:
        """Directory for SQLite online backups."""
        return self.data_dir / "backups"

    @property
    def applications_dir(self) -> Path:
        """Directory for generated job application artifacts."""
        return self.data_dir / "Applications"

    @property
    def effective_gmail_token_file(self) -> Path:
        """Prefer writable uploaded/GCS token in data_dir over read-only mounted secret if present."""
        runtime_copy = self.data_dir / "secrets" / "gmail_token.json"
        if runtime_copy.is_file():
            return runtime_copy
        return self.gmail_token_file

    def masked_summary(self) -> dict[str, object]:
        """Return settings safe for diagnostics or UI display without secret values."""
        return {
            "app_env": self.app_env,
            "log_level": self.log_level,
            "tz": self.tz,
            "api_key_status": _mask_secret(self.api_key),
            "frontend_origin": self.frontend_origin,
            "llm_provider": self.llm_provider,
            "gemini_api_key_status": _mask_secret(self.gemini_api_key),
            "gemini_model": self.gemini_model,
            "openrouter_api_key_status": _mask_secret(self.openrouter_api_key),
            "openrouter_model": self.openrouter_model,
            "search_provider": self.search_provider,
            "search_api_key_status": _mask_secret(self.search_api_key),
            "mail_provider": self.mail_provider,
            "smtp_pass_status": _mask_secret(self.smtp_pass),
            "send_mode": self.send_mode,
            "max_jobs_per_run": self.max_jobs_per_run,
            "max_emails_per_day": self.max_emails_per_day,
            "schedule_cron": self.schedule_cron,
            "data_dir": str(self.data_dir),
        }


def _apply_dotenv_text_to_environ(dotenv_text: str) -> None:
    """Populate os.environ from dotenv key=value text without overriding explicit process env."""
    parsed = dotenv_values(stream=io.StringIO(dotenv_text))
    for k, v in parsed.items():
        if k and v is not None and not v.strip().startswith("#") and not os.environ.get(k):
            os.environ[k] = v


def load_gcp_dotenv_secrets() -> None:
    """Load dotenv secrets from an explicit ENV_SECRETS_FILE, container mount, or GCP Secret Manager.

    Skipped during normal local development so repo-root secrets.txt never overrides .env / backend/.env.
    """
    explicit_file = os.environ.get("ENV_SECRETS_FILE", "").strip()
    candidates = [
        Path(explicit_file) if explicit_file else None,
        _DEFAULT_SECRETS_FILE,
    ]
    for path in candidates:
        if path is not None and path.is_file():
            try:
                _apply_dotenv_text_to_environ(path.read_text(encoding="utf-8-sig"))
                return
            except Exception as exc:
                _logger.warning("Failed reading secrets dotenv file %s: %s", path, exc)

    secret_name = os.environ.get("GCP_ENV_SECRET_NAME", "").strip()
    project_id = os.environ.get("GCP_PROJECT_ID", "").strip()
    if not (secret_name and project_id):
        return

    try:
        import google.auth
        from google.auth.transport.requests import Request as GoogleAuthRequest
        import httpx

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if creds and not creds.valid:
            creds.refresh(GoogleAuthRequest())
        if creds and creds.token:
            url = (
                f"https://secretmanager.googleapis.com/v1/projects/{project_id}"
                f"/secrets/{secret_name}/versions/latest:access"
            )
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(url, headers={"Authorization": f"Bearer {creds.token}"})
            if resp.status_code == 200:
                raw_b64 = ((resp.json().get("payload") or {}).get("data")) or ""
                if raw_b64:
                    _apply_dotenv_text_to_environ(base64.b64decode(raw_b64).decode("utf-8-sig"))
    except Exception as exc:
        _logger.warning("Failed fetching dotenv secrets from GCP Secret Manager: %s", exc)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache validated application settings (hydrating GCP dotenv secrets if active)."""
    load_gcp_dotenv_secrets()
    return Settings()  # type: ignore[call-arg]
