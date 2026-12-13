"""Facts Ledger persistence, diff detection, and strict anti-fabrication validation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import FactsLedger, Resume
from app.services.resume_parser import (
    KNOWN_CLOUD_PLATFORMS,
    KNOWN_SKILLS,
    KNOWN_TOOLS,
)
from app.utils.hashing import sha256_text
from app.utils.paths import non_overwriting_path

_METRIC_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?(?:%|x\b)", re.IGNORECASE)

ABBREVIATION_ALIASES: dict[str, set[str]] = {
    "genai": {"genai", "generative ai"},
    "generative ai": {"genai", "generative ai"},
    "gcp": {"gcp", "google cloud", "google cloud platform"},
    "google cloud": {"gcp", "google cloud", "google cloud platform"},
    "google cloud platform": {"gcp", "google cloud", "google cloud platform"},
    "azure": {"azure", "microsoft azure"},
    "microsoft azure": {"azure", "microsoft azure"},
    "aws": {"aws", "amazon web services"},
    "amazon web services": {"aws", "amazon web services"},
}


def ledger_material_hash(ledger: dict[str, Any]) -> str:
    """Hash core factual sections (excluding raw_text formatting noise)."""
    core = {k: v for k, v in ledger.items() if k != "raw_text"}
    return sha256_text(json.dumps(core, sort_keys=True, ensure_ascii=False))


def get_active_ledger(db: Session) -> tuple[Resume, FactsLedger] | None:
    """Return the active Resume and its latest FactsLedger row, if any."""
    resume = db.execute(
        select(Resume).where(Resume.is_active.is_(True)).order_by(Resume.id.desc()).limit(1)
    ).scalar_one_or_none()
    if resume is None:
        return None
    ledger = db.execute(
        select(FactsLedger)
        .where(FactsLedger.resume_id == resume.id)
        .order_by(FactsLedger.version.desc(), FactsLedger.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if ledger is None:
        return None
    return resume, ledger


def write_master_ledger_file(data_dir: Path, ledger: dict[str, Any]) -> Path:
    """Write DATA_DIR/Applications/Master/Facts_Ledger.json safely."""
    master_dir = data_dir / "Applications" / "Master"
    master_dir.mkdir(parents=True, exist_ok=True)
    target = master_dir / "Facts_Ledger.json"
    serializable = {k: v for k, v in ledger.items() if k != "raw_text"}
    target.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def copy_base_resume_to_master(
    data_dir: Path,
    source_bytes: bytes,
    yyyymmdd: str,
    ext: str,
) -> Path:
    """Save Base_Resume_{YYYYMMDD}.ext under Applications/Master without overwriting."""
    master_dir = data_dir / "Applications" / "Master"
    master_dir.mkdir(parents=True, exist_ok=True)
    clean_ext = ext.lstrip(".")
    candidate = master_dir / f"Base_Resume_{yyyymmdd}.{clean_ext}"
    final_path = non_overwriting_path(candidate)
    final_path.write_bytes(source_bytes)
    return final_path


def collect_allowed_terms(ledger: dict[str, Any]) -> set[str]:
    """Collect normalized skills, tools, cloud terms, employers, and metrics from ledger."""
    allowed: set[str] = set()
    for skill in ledger.get("skills", []):
        name = skill.get("name") if isinstance(skill, dict) else str(skill)
        if name:
            allowed.add(name.lower())
    for bucket in ("tools", "cloud", "certifications", "education", "achievements", "publications"):
        for item in ledger.get(bucket, []):
            if item:
                allowed.add(str(item).lower())
    for exp in ledger.get("experience", []):
        if isinstance(exp, dict):
            if exp.get("employer"):
                allowed.add(str(exp["employer"]).lower())
            if exp.get("title"):
                allowed.add(str(exp["title"]).lower())
            for metric in exp.get("metrics", []):
                allowed.add(str(metric).lower())
    for proj in ledger.get("projects", []):
        if isinstance(proj, dict):
            for tech in proj.get("tech", []):
                allowed.add(str(tech).lower())
    return allowed


def validate_claims_against_ledger(
    text: str,
    ledger: dict[str, Any],
) -> tuple[bool, list[str]]:
    """Verify every known tech/skill claim and percentage/multiplier metric traces to ledger.

    Returns (is_valid, list_of_unverified_claims).
    """
    allowed_terms = collect_allowed_terms(ledger)
    raw_ledger_text = json.dumps(ledger, ensure_ascii=False).lower()
    unverified: list[str] = []

    vocabulary = KNOWN_TOOLS + KNOWN_CLOUD_PLATFORMS + KNOWN_SKILLS
    lowered = text.lower()
    for term in vocabulary:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term.lower())}(?![A-Za-z0-9])")
        if pattern.search(lowered):
            t_low = term.lower()
            aliases = ABBREVIATION_ALIASES.get(t_low, {t_low})
            supported = any(
                alias in allowed_terms
                or re.search(
                    rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])",
                    raw_ledger_text,
                )
                for alias in aliases
            )
            if not supported:
                unverified.append(f"Unverified skill/tool claim: {term}")

    for metric in _METRIC_TOKEN_RE.findall(text):
        m_low = metric.lower()
        if m_low not in allowed_terms and m_low not in raw_ledger_text:
            unverified.append(f"Unverified metric claim: {metric}")

    return len(unverified) == 0, sorted(set(unverified))
