"""Phase 3 job fit scoring (0-100) anchored to the candidate's Facts Ledger."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.models import ScoreDecision
from app.services.facts_ledger import collect_allowed_terms

SKILL_SYNONYMS: dict[str, set[str]] = {
    "genai": {"genai", "generative ai", "llm", "llms", "azure openai", "vertex ai"},
    "generative ai": {"genai", "generative ai", "llm", "llms"},
    "llm": {"llm", "llms", "genai", "generative ai"},
    "gcp": {"gcp", "google cloud", "google cloud platform", "bigquery", "vertex ai"},
    "google cloud": {"gcp", "google cloud", "google cloud platform", "bigquery", "vertex ai"},
    "azure": {"azure", "microsoft azure", "azure openai", "synapse", "azure data factory"},
    "microsoft azure": {"azure", "microsoft azure", "azure openai"},
    "databricks": {"databricks", "delta lake", "mlflow", "pyspark"},
    "power bi": {"power bi", "powerbi"},
    "sas": {"sas"},
    "sql": {"sql", "t-sql", "postgresql", "bigquery"},
    "alteryx": {"alteryx"},
    "python": {"python", "pyspark"},
    "rag": {"rag", "retrieval augmented generation"},
}

TRACKED_JD_SKILLS = [
    "Generative AI",
    "GenAI",
    "LLM",
    "RAG",
    "GCP",
    "Google Cloud",
    "Vertex AI",
    "Azure",
    "Azure OpenAI",
    "Databricks",
    "Delta Lake",
    "MLflow",
    "SAS",
    "SQL",
    "Power BI",
    "Alteryx",
    "Python",
    "PySpark",
    "LangChain",
    "Snowflake",
    "AWS",
    "Kubernetes",
    "Tableau",
    "dbt",
]

SENIOR_SIGNALS = ("lead", "manager", "principal", "architect", "head", "director", "staff")
JUNIOR_SIGNALS = ("intern", "trainee", "fresher", "junior", "entry-level", "entry level")

NEGATIVE_ROLE_KEYWORDS = (
    "sales",
    "account executive",
    "business development",
    "marketing",
    "hr",
    "recruiter",
    "talent acquisition",
    "finance",
    "legal",
    "director of sales",
    "gsi partner",
    "psychiatrist",
)
POSITIVE_ROLE_KEYWORDS = (
    "data",
    "analytics",
    "ai",
    "genai",
    "generative ai",
    "machine learning",
    "ml",
    "bi",
    "business intelligence",
    "reporting",
    "power bi",
    "tableau",
    "alteryx",
    "sas",
    "sql",
    "databricks",
    "architect",
    "scientist",
    "delivery",
    "engineer",
    "cloud",
)


def is_negative_role_title(title: str) -> str | None:
    """Return matched negative keyword if title belongs to a non-tech/excluded discipline."""
    low = title.lower()
    for kw in NEGATIVE_ROLE_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", low):
            return kw
    return None
JUNIOR_SIGNALS = ("intern", "trainee", "junior", "fresher", "entry-level", "entry level")


@dataclass
class ScoreBreakdown:
    """Detailed fit score output matching the job_scores table."""

    total: int
    skills: int
    seniority: int
    domain: int
    location: int
    quality: int
    penalties: list[dict[str, Any]]
    matched: list[str]
    gaps: list[str]
    decision: ScoreDecision
    reason: str


def _term_in_text(term: str, lowered_text: str) -> bool:
    pattern = rf"(?<![A-Za-z0-9]){re.escape(term.lower())}(?![A-Za-z0-9])"
    return bool(re.search(pattern, lowered_text))


def _extract_must_and_nice(jd_text: str) -> tuple[list[str], list[str]]:
    """Split JD skill mentions into must-have and nice-to-have buckets."""
    must_haves: list[str] = []
    nice_to_haves: list[str] = []

    nice_section = ""
    must_section = jd_text
    split_match = re.split(
        r"(?:nice to have|good to have|preferred qualifications|bonus skills)[:\s]*",
        jd_text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    if len(split_match) == 2:
        must_section, nice_section = split_match

    must_low = must_section.lower()
    nice_low = nice_section.lower()

    for skill in TRACKED_JD_SKILLS:
        if _term_in_text(skill, must_low):
            must_haves.append(skill)
        elif nice_section and _term_in_text(skill, nice_low):
            nice_to_haves.append(skill)

    return must_haves, nice_to_haves


def _ledger_supports_skill(skill: str, allowed_terms: set[str], ledger_raw_low: str) -> bool:
    """Check whether the Facts Ledger supports a skill directly or via synonym."""
    s_low = skill.lower()
    candidates = SKILL_SYNONYMS.get(s_low, {s_low})
    for cand in candidates:
        if cand in allowed_terms or _term_in_text(cand, ledger_raw_low):
            return True
    return False


def score_job_against_ledger(
    title: str,
    company_name: str,
    location: str,
    work_mode: str,
    jd_text: str,
    ledger: dict[str, Any],
    exp_min: int | None = None,
    exp_max: int | None = None,
    candidate_exp_years: float | None = None,
    preferred_locations: list[str] | None = None,
    preferred_industries: list[str] | None = None,
    min_apply_score: int = 70,
) -> ScoreBreakdown:
    """Score a job 0-100 per Phase 3.3 + Task 23 role-mismatch rejection."""
    neg_hit = is_negative_role_title(title)
    if neg_hit is not None:
        return ScoreBreakdown(
            total=0,
            skills=0,
            seniority=0,
            domain=0,
            location=0,
            quality=0,
            penalties=[
                {
                    "code": "ROLE_MISMATCH",
                    "points": -100,
                    "reason": f"Non-tech/excluded role keyword '{neg_hit}' in title '{title}'",
                }
            ],
            matched=[],
            gaps=[],
            decision=ScoreDecision.SKIP,
            reason=f"Role Mismatch — Skipped non-tech role ({neg_hit})",
        )

    allowed_terms = collect_allowed_terms(ledger)
    ledger_raw_low = str(ledger.get("raw_text", "")).lower()

    must_haves, nice_to_haves = _extract_must_and_nice(jd_text)
    matched: list[str] = []
    gaps: list[str] = []

    must_matched = 0
    for skill in must_haves:
        if _ledger_supports_skill(skill, allowed_terms, ledger_raw_low):
            matched.append(skill)
            must_matched += 1
        else:
            gaps.append(skill)

    nice_matched = 0
    for skill in nice_to_haves:
        if _ledger_supports_skill(skill, allowed_terms, ledger_raw_low):
            matched.append(skill)
            nice_matched += 1

    # 1. Skills & tools match (max 40; must-haves weighted 2x nice-to-haves)
    weighted_total = (2 * len(must_haves)) + len(nice_to_haves)
    has_positive_title = any(_term_in_text(pk, title.lower()) for pk in POSITIVE_ROLE_KEYWORDS)
    if weighted_total == 0:
        skills_score = 24 if matched else (16 if has_positive_title else 0)
    else:
        weighted_hits = (2 * must_matched) + nice_matched
        skills_score = round(40 * (weighted_hits / weighted_total))

    # 2. Seniority & experience match (max 25)
    title_low = title.lower()
    has_senior_title = any(sig in title_low for sig in SENIOR_SIGNALS)
    has_junior_title = any(sig in title_low for sig in JUNIOR_SIGNALS) and not has_senior_title

    cand_exp = candidate_exp_years
    if cand_exp is None:
        cand_exp = ledger.get("identity", {}).get("total_exp_years")

    if has_junior_title:
        seniority_score = 5
    elif has_senior_title:
        seniority_score = 22
    else:
        seniority_score = 15

    if cand_exp is not None and exp_min is not None:
        if cand_exp >= exp_min and (exp_max is None or cand_exp <= exp_max + 4):
            seniority_score = min(25, seniority_score + 3)
        elif cand_exp + 2 < exp_min:
            seniority_score = max(8, seniority_score - 8)

    # 3. Domain / industry relevance (max 15)
    jd_low = jd_text.lower()
    domain_score = 10
    if preferred_industries:
        if any(ind.lower() in jd_low for ind in preferred_industries if ind.strip()):
            domain_score = 15
    elif any(kw in jd_low for kw in ("enterprise", "analytics", "ai", "cloud", "data platform")):
        domain_score = 14

    # 4. Location & work mode (max 10)
    loc_low = f"{location} {work_mode}".lower()
    pref_locs = [p.lower() for p in (preferred_locations or []) if p.strip()]
    if pref_locs and any(p in loc_low for p in pref_locs):
        location_score = 10
    elif any(city in loc_low for city in ("bengaluru", "bangalore", "hyderabad", "pune", "remote", "india")):
        location_score = 9
    else:
        location_score = 5

    # 5. Company quality & role clarity (max 10)
    quality_score = 6
    if company_name.strip() and company_name.lower() != "unknown":
        quality_score += 2
    if len(jd_text.strip()) >= 250:
        quality_score += 2
    elif len(jd_text.strip()) < 80:
        quality_score = 3

    # Penalties
    penalties: list[dict[str, Any]] = []
    if len(gaps) > 2:
        penalties.append({"code": "MISSING_MUST_HAVES", "points": -10, "reason": f"{len(gaps)} must-have skills missing"})
    if has_junior_title:
        penalties.append({"code": "JUNIOR_ROLE", "points": -15, "reason": "Role appears hands-on junior"})
    if len(jd_text.strip()) < 80:
        penalties.append({"code": "VAGUE_JD", "points": -10, "reason": "JD text is overly short/vague"})

    penalty_sum = sum(p["points"] for p in penalties)
    raw_total = skills_score + seniority_score + domain_score + location_score + quality_score + penalty_sum
    total = max(0, min(100, raw_total))

    decision = ScoreDecision.APPLY if total >= min_apply_score else ScoreDecision.SKIP
    if decision == ScoreDecision.APPLY:
        reason = f"Score {total}/100 (>= {min_apply_score}); matched {', '.join(matched[:5]) or 'core profile'}"
    else:
        gap_note = f"; gaps: {', '.join(gaps[:4])}" if gaps else ""
        reason = f"Score {total}/100 (< {min_apply_score}){gap_note}"

    return ScoreBreakdown(
        total=total,
        skills=skills_score,
        seniority=seniority_score,
        domain=domain_score,
        location=location_score,
        quality=quality_score,
        penalties=penalties,
        matched=matched,
        gaps=gaps,
        decision=decision,
        reason=reason,
    )
