"""Advancement 5: Critic Agent with versioned quality rubrics & self-critique loop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.agent.guards import compute_truthful_keyword_coverage, find_placeholders
from app.models import Critique
from app.services.facts_ledger import validate_claims_against_ledger
from app.utils.time_ist import utc_now_iso

CRITIC_RUBRIC_VERSION = "critic_v1.0"
CLICHE_PHRASES = ("i am writing to apply", "team player", "hard-working", "hard working")


@dataclass
class CritiqueResult:
    artifact: str
    score: float
    passed: bool
    failures: list[str]
    loop_count: int = 1


def critique_resume_artifact(
    resume_text: str,
    ledger: dict[str, Any],
    ats_score: float,
    truthful_keywords: list[str],
    loop_count: int = 1,
) -> CritiqueResult:
    """Score tailored resume against fabrication guard, ATS >= 80 (or 70 sparse), and coverage."""
    failures: list[str] = []
    score = 100.0

    claims_ok, unverified = validate_claims_against_ledger(resume_text, ledger)
    if not claims_ok:
        failures.append(f"Fabrication guard failed: {unverified}")
        score -= 50.0

    min_ats = 80.0 if len(truthful_keywords) >= 3 else 70.0
    if ats_score < min_ats:
        failures.append(f"ATS score {ats_score} below target {min_ats}")
        score -= 20.0

    coverage = compute_truthful_keyword_coverage(resume_text, truthful_keywords)
    if coverage < 0.70:
        failures.append(f"Truthful JD keyword coverage {coverage:.0%} < 70%")
        score -= 20.0

    if find_placeholders(resume_text):
        failures.append("Leftover placeholder tokens detected")
        score -= 20.0

    score = max(0.0, round(score, 1))
    return CritiqueResult(
        artifact="resume",
        score=score,
        passed=len(failures) == 0 and score >= 75.0,
        failures=failures,
        loop_count=loop_count,
    )


def critique_cover_letter_artifact(
    cover_text: str,
    company_name: str,
    hook_text: str = "",
    loop_count: int = 1,
) -> CritiqueResult:
    """Score cover letter: company hook, <= 1 page (450 words), no cliches or placeholders."""
    failures: list[str] = []
    score = 100.0
    low = cover_text.lower()
    words = len(cover_text.split())

    if company_name.lower() not in low:
        failures.append("Missing target company name")
        score -= 25.0
    if hook_text and not any(tok in low for tok in hook_text.lower().split()[:3] if len(tok) > 3):
        failures.append("Company personalization hook not integrated")
        score -= 15.0
    if words > 450 or words < 80:
        failures.append(f"Word count {words} outside concise 1-page bounds (80-450)")
        score -= 15.0
    for cliche in CLICHE_PHRASES:
        if cliche in low:
            failures.append(f"Cliche phrase detected: '{cliche}'")
            score -= 15.0
    if find_placeholders(cover_text):
        failures.append("Leftover placeholder tokens detected")
        score -= 25.0

    score = max(0.0, round(score, 1))
    return CritiqueResult(
        artifact="cover_letter",
        score=score,
        passed=len(failures) == 0 and score >= 75.0,
        failures=failures,
        loop_count=loop_count,
    )


def critique_email_artifact(
    subject: str,
    body: str,
    company_name: str,
    job_title: str,
    loop_count: int = 1,
) -> CritiqueResult:
    """Score outreach email: <= 150 words, subject matches role, company/role in body, no placeholders."""
    failures: list[str] = []
    score = 100.0
    words = len(body.split())
    if words > 165:
        failures.append(f"Email body {words} words exceeds concise <= 150-word guideline")
        score -= 15.0
    if job_title.lower() not in subject.lower():
        failures.append("Email subject missing target job title")
        score -= 25.0
    combined_low = f"{subject}\n{body}".lower()
    if company_name.lower() not in combined_low or job_title.lower() not in combined_low:
        failures.append("Company or role mismatch in email")
        score -= 25.0
    if find_placeholders(combined_low):
        failures.append("Leftover placeholder tokens detected")
        score -= 30.0

    score = max(0.0, round(score, 1))
    return CritiqueResult(
        artifact="email",
        score=score,
        passed=len(failures) == 0 and score >= 75.0,
        failures=failures,
        loop_count=loop_count,
    )


def critique_interview_prep_artifact(
    prep_data: dict[str, Any],
    loop_count: int = 1,
) -> CritiqueResult:
    """Score Stage 6.5 interview prep: >= 10 technical questions + 5 questions to ask."""
    failures: list[str] = []
    score = 100.0
    tech = prep_data.get("technical_questions", [])
    ask = prep_data.get("questions_to_ask", [])
    if len(tech) < 10:
        failures.append(f"Only {len(tech)} technical questions (< 10)")
        score -= 30.0
    if len(ask) < 5:
        failures.append(f"Only {len(ask)} interviewer questions (< 5)")
        score -= 15.0

    score = max(0.0, round(score, 1))
    return CritiqueResult(
        artifact="interview_prep",
        score=score,
        passed=len(failures) == 0 and score >= 75.0,
        failures=failures,
        loop_count=loop_count,
    )


def save_critique(db: Session, job_id: int, result: CritiqueResult) -> Critique:
    """Persist Critique evaluation row to SQLite."""
    row = Critique(
        job_id=job_id,
        artifact=result.artifact,
        score=result.score,
        rubric_version=CRITIC_RUBRIC_VERSION,
        failures_json=result.failures,
        loop_count=result.loop_count,
        passed=result.passed,
        evaluated_at=utc_now_iso(),
    )
    db.add(row)
    db.flush()
    return row
