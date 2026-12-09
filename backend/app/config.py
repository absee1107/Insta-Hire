"""Application configuration loaded from environment variables via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _mask_secret(secret: SecretStr | None) -> str:
    """Return a safe display mask without revealing any secret characters."""
    if secret is None:
        return "unset"
    value = secret.get_secret_value()
    return "configured" if value else "unset"


class Settings(BaseSettings):
    """Typed runtime settings for JobPilot backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_env: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"
    tz: str = "Asia/Kolkata"
    api_key: SecretStr = Field(..., description="API key required for protected endpoints")
    frontend_origin: str = "http://localhost:5173"

    # Database
    database_url: str = "sqlite:///./data/jobpilot.db"

    # Gemini
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""

    # Search
    search_provider: str = ""
    search_api_key: SecretStr = SecretStr("")

    # Mail
    mail_provider: Literal["gmail", "imap"] = "gmail"
    gmail_credentials_file: Path = Path("./secrets/gmail_credentials.json")
    gmail_token_file: Path = Path("./secrets/gmail_token.json")
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_pass: SecretStr = SecretStr("")

    # Behaviour
    send_mode: Literal["DRAFT_ONLY", "AUTO_SEND"] = "DRAFT_ONLY"
    max_jobs_per_run: int = Field(default=15, ge=1, le=100)
    max_emails_per_day: int = Field(default=10, ge=1, le=50)
    schedule_cron: str = "0 7 * * *"
    data_dir: Path = Path("./data")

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

    def masked_summary(self) -> dict[str, object]:
        """Return settings safe for diagnostics or UI display without secret values."""
        return {
            "app_env": self.app_env,
            "log_level": self.log_level,
            "tz": self.tz,
            "api_key_status": _mask_secret(self.api_key),
            "frontend_origin": self.frontend_origin,
            "gemini_api_key_status": _mask_secret(self.gemini_api_key),
            "gemini_model": self.gemini_model,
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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache validated application settings."""
    return Settings()  # type: ignore[call-arg]
