"""User-customizable Task 25 configuration persisted in SQLite `settings` + `data/user_config.json`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models import CandidateProfile
from app.repositories import get_setting, upsert_setting

DEFAULT_SEARCH_PROFILES: list[dict[str, Any]] = [
    {
        "name": "GenAI / AI Solution Architect",
        "keywords": ["Azure OpenAI", "Vertex AI", "Databricks", "RAG", "LLM"],
        "enabled": True,
    },
    {
        "name": "Data Analytics Manager / BI Manager",
        "keywords": ["SQL", "Power BI", "Tableau", "Alteryx", "SAS"],
        "enabled": True,
    },
    {
        "name": "Delivery Manager / Program Manager",
        "keywords": ["GenAI", "Analytics", "Cloud", "Stakeholder", "Agile"],
        "enabled": True,
    },
    {
        "name": "Cloud Architect (Azure/GCP)",
        "keywords": ["Azure", "GCP", "Databricks", "BigQuery", "Data Factory"],
        "enabled": True,
    },
    {
        "name": "Freelance Data Consultant",
        "keywords": ["Upwork", "Power BI", "GenAI", "Python", "SQL"],
        "enabled": True,
    },
]

DEFAULT_LOCATIONS: list[str] = [
    "Bengaluru",
    "Hyderabad",
    "Pune",
    "Gurugram",
    "Noida",
    "Mumbai",
    "Chennai",
    "Remote India",
]

DEFAULT_ACTIVE_SOURCES: list[str] = [
    "remotive_public",
    "remoteok_data",
    "arbeitnow_public",
    "jobicy_data",
    "indeed_rss",
    "weworkremotely_rss",
    "himalayas_public",
    "hn_hiring_public",
    "company_careers",
    "freelance_feeds",
]

PORTAL_CATALOG: list[dict[str, str]] = [
    {"id": "remotive_public", "label": "Remotive", "category": "Global/Remote", "mode": "Public JSON API"},
    {"id": "remoteok_data", "label": "RemoteOK", "category": "Global/Remote", "mode": "Public JSON API"},
    {"id": "arbeitnow_public", "label": "Arbeitnow", "category": "Global/Remote", "mode": "Public JSON API"},
    {"id": "jobicy_data", "label": "Jobicy", "category": "Global/Remote", "mode": "Public JSON API"},
    {"id": "weworkremotely_rss", "label": "WeWorkRemotely", "category": "Global/Remote", "mode": "Public RSS"},
    {"id": "himalayas_public", "label": "Himalayas Remote", "category": "Global/Remote", "mode": "Public JSON API"},
    {"id": "hn_hiring_public", "label": "HN Who's Hiring", "category": "Global/Remote", "mode": "Public Algolia API"},
    {"id": "indeed_rss", "label": "Indeed India RSS", "category": "Indian Job Boards", "mode": "Public RSS"},
    {"id": "company_careers", "label": "Company Career Pages (Lever/Greenhouse)", "category": "Company Career Pages", "mode": "Public Board API"},
    {"id": "freelance_feeds", "label": "Freelance Data & AI Gigs (Upwork/Freelancer/Remote)", "category": "Freelance Platforms", "mode": "Public RSS / Search"},
    {"id": "naukri_search", "label": "Naukri (via Search API)", "category": "Indian Job Boards", "mode": "Google Jobs / SerpAPI"},
    {"id": "jobs_ahead_search", "label": "JobsAhead / Monster / Foundit (via Search API)", "category": "Indian Job Boards", "mode": "Google Jobs / SerpAPI"},
    {"id": "linkedin_search", "label": "LinkedIn Remote / India (via Search API)", "category": "Global/Remote", "mode": "Google Jobs / SerpAPI"},
    {"id": "indian_boards_search", "label": "TimesJobs / Shine / Hirist / Instahyre / CutShort / iimjobs", "category": "Indian Job Boards", "mode": "Google Jobs / SerpAPI"},
    {"id": "upwork_freelancer_search", "label": "Upwork / Freelancer / Toptal / Fiverr / Truelancer", "category": "Freelance Platforms", "mode": "Search API / Manual"},
]


class SearchProfileConfig(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)
    enabled: bool = True


class UserSearchConfig(BaseModel):
    """User-editable Task 25 configuration (stored in SQLite settings & synced to user_config.json)."""

    search_profiles: list[SearchProfileConfig] = Field(
        default_factory=lambda: [SearchProfileConfig(**p) for p in DEFAULT_SEARCH_PROFILES]
    )
    locations: list[str] = Field(default_factory=lambda: list(DEFAULT_LOCATIONS))
    remote_only_global: bool = True
    sources_enabled: list[str] = Field(default_factory=lambda: list(DEFAULT_ACTIVE_SOURCES))
    daily_limit: int = Field(default=20, ge=1, le=100)
    default_cc: str = ""
    default_bcc: str = ""
    cover_letter_template: str = ""
    email_body_template: str = ""


USER_CONFIG_SETTING_KEY = "USER_SEARCH_CONFIG"


def get_user_search_config(db: Session) -> UserSearchConfig:
    """Load persisted UserSearchConfig from DB `settings` table with safe defaults."""
    raw = get_setting(db, USER_CONFIG_SETTING_KEY, None)
    if isinstance(raw, dict):
        try:
            return UserSearchConfig.model_validate(raw)
        except Exception:
            pass
    return UserSearchConfig()


def save_user_search_config(
    db: Session,
    config: UserSearchConfig,
    data_dir: Path | None = None,
) -> UserSearchConfig:
    """Persist UserSearchConfig in DB and mirror non-secret JSON to data/user_config.json."""
    payload = config.model_dump()
    upsert_setting(db, USER_CONFIG_SETTING_KEY, payload)
    if data_dir is not None:
        try:
            data_dir.mkdir(parents=True, exist_ok=True)
            cfg_path = data_dir / "user_config.json"
            cfg_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass
    return config


def build_effective_target_roles(
    config: UserSearchConfig,
    profile: CandidateProfile | None,
) -> list[str]:
    """Combine enabled multi-profile names with CandidateProfile target_roles without duplicates."""
    roles: list[str] = []
    seen: set[str] = set()
    for p in config.search_profiles:
        if p.enabled and p.name.strip():
            key = p.name.strip().lower()
            if key not in seen:
                seen.add(key)
                roles.append(p.name.strip())
    for r in (profile.target_roles_json if profile else []):
        clean = str(r).strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            roles.append(clean)
    return roles
