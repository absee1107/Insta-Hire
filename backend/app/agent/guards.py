"""Safety guards: send gates G1-G8, placeholder detection, keyword coverage, rate limits."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.models import ConfidenceLevel

_PLACEHOLDER_PATTERNS = [
    re.compile(r"\{\{[^}]*\}\}"),
    re.compile(r"\[\[[^\]]*\]\]"),
    re.compile(r"\bTBD\b", re.IGNORECASE),
    re.compile(r"\bLorem\b", re.IGNORECASE),
]

MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024


def find_placeholders(text: str) -> list[str]:
    """Detect forbidden leftover placeholder tokens (Rule R10)."""
    matches: list[str] = []
    for pattern in _PLACEHOLDER_PATTERNS:
        matches.extend(pattern.findall(text))
    return matches


def compute_truthful_keyword_coverage(resume_text: str, truthful_keywords: list[str]) -> float:
    """Compute ratio [0.0..1.0] of truthful JD keywords present in tailored resume."""
    if not truthful_keywords:
        return 1.0
    lowered = resume_text.lower()
    hits = sum(
        1
        for kw in truthful_keywords
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(kw.lower())}(?![A-Za-z0-9])", lowered)
    )
    return hits / len(truthful_keywords)


@dataclass
class SendGateEvaluation:
    """Outcome of all 8 AUTO_SEND gates (G1..G8)."""

    all_passed: bool
    gates: dict[str, dict[str, Any]]
    failed_gates: list[str]


def evaluate_send_gates(
    *,
    email_confidence: ConfidenceLevel | None,
    fit_score: int,
    last_contacted_at: str | None,
    already_emailed_for_job: bool,
    daily_sent_count: int,
    max_emails_per_day: int,
    company_name: str,
    job_title: str,
    email_subject: str,
    email_body: str,
    attachment_paths: list[Path],
    excluded_companies: list[str],
    now_utc: datetime | None = None,
) -> SendGateEvaluation:
    """Evaluate Phase 7.4 send gates G1..G8 deterministically."""
    now = now_utc or datetime.now(UTC)

    # G1: Email confidence = HIGH
    g1_ok = email_confidence == ConfidenceLevel.HIGH

    # G2: Fit score >= 80
    g2_ok = fit_score >= 80

    # G3: Recipient not contacted in 7 days and not emailed for same job twice
    g3_ok = not already_emailed_for_job
    if g3_ok and last_contacted_at:
        try:
            last_dt = datetime.fromisoformat(last_contacted_at)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=UTC)
            if now - last_dt < timedelta(days=7):
                g3_ok = False
        except ValueError:
            g3_ok = False

    # G4: Daily send count < MAX_EMAILS_PER_DAY
    g4_ok = daily_sent_count < max_emails_per_day

    # G5: Company/role names in body/subject match JD
    combined = f"{email_subject}\n{email_body}".lower()
    g5_ok = bool(company_name.strip()) and bool(job_title.strip()) and (
        company_name.strip().lower() in combined and job_title.strip().lower() in combined
    )

    # G6: No placeholders or mismatches
    placeholders = find_placeholders(combined)
    g6_ok = len(placeholders) == 0

    # G7: Attachments present and total size < 8 MB
    total_size = 0
    all_exist = len(attachment_paths) > 0
    for path in attachment_paths:
        if not path.exists() or not path.is_file():
            all_exist = False
        else:
            total_size += path.stat().st_size
    g7_ok = all_exist and total_size < MAX_ATTACHMENT_BYTES

    # G8: Not an excluded company
    excluded_set = {c.strip().lower() for c in excluded_companies if c.strip()}
    comp_low = company_name.strip().lower()
    g8_ok = comp_low not in excluded_set and not any(ex in comp_low for ex in excluded_set)

    gates: dict[str, dict[str, Any]] = {
        "G1_email_confidence_high": {"passed": g1_ok, "value": email_confidence.value if email_confidence else "NONE"},
        "G2_fit_score_80_plus": {"passed": g2_ok, "value": fit_score},
        "G3_not_contacted_7_days": {"passed": g3_ok, "last_contacted_at": last_contacted_at, "duplicate_job": already_emailed_for_job},
        "G4_daily_send_cap": {"passed": g4_ok, "sent_today": daily_sent_count, "max": max_emails_per_day},
        "G5_company_role_match": {"passed": g5_ok},
        "G6_no_placeholders": {"passed": g6_ok, "found": placeholders},
        "G7_attachments_valid": {"passed": g7_ok, "count": len(attachment_paths), "total_bytes": total_size},
        "G8_not_excluded_company": {"passed": g8_ok},
    }
    failed = [name for name, info in gates.items() if not info["passed"]]
    return SendGateEvaluation(all_passed=len(failed) == 0, gates=gates, failed_gates=failed)
