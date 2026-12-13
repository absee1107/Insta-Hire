"""Advancement 3: ATS Simulator (0-100 rubric) and Resume A/B Testing Engine."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools.docs import ResumeSectionDoc
from app.models import AtsReport, Job
from app.utils.time_ist import utc_now_iso

RUBRIC_VERSION = "ats_v1.0"

ATS_SYNONYM_MAP: dict[str, set[str]] = {
    "genai": {"genai", "generative ai", "llm", "llms", "gpt", "azure openai"},
    "generative ai": {"genai", "generative ai", "llm", "llms", "gpt"},
    "azure openai": {"azure openai", "aoai", "openai", "azure"},
    "gcp": {"gcp", "google cloud", "google cloud platform", "vertex ai", "bigquery"},
    "google cloud": {"gcp", "google cloud", "google cloud platform", "vertex ai", "bigquery"},
    "azure": {"azure", "microsoft azure", "azure openai", "synapse"},
    "databricks": {"databricks", "delta lake", "mlflow", "pyspark"},
    "power bi": {"power bi", "powerbi"},
    "sql": {"sql", "t-sql", "postgresql", "bigquery"},
    "sas": {"sas"},
    "alteryx": {"alteryx"},
    "python": {"python", "pyspark"},
}

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?(?:%|x|\+)?\b")


@dataclass
class AtsEvaluation:
    """Breakdown of ATS simulation rubric (50% keywords + 20% format + 15% sections + 15% quant)."""

    variant: str
    score: float
    keyword_score: float
    format_score: float
    section_score: float
    quantification_score: float
    gaps: list[str]
    details: dict[str, Any]


def _term_matches(term: str, text_low: str, synonym_map: dict[str, set[str]]) -> bool:
    t_low = term.lower()
    candidates = synonym_map.get(t_low, {t_low})
    return any(
        re.search(rf"(?<![A-Za-z0-9]){re.escape(c)}(?![A-Za-z0-9])", text_low)
        for c in candidates
    )


def evaluate_resume_ats(
    resume_doc: ResumeSectionDoc,
    jd_keywords: list[str],
    variant: str,
    synonym_map: dict[str, set[str]] | None = None,
) -> AtsEvaluation:
    """Evaluate a tailored resume against the A3 0-100 ATS rubric."""
    synonyms = synonym_map or ATS_SYNONYM_MAP
    plain = resume_doc.to_plain_text()
    low = plain.lower()

    # 1. Keyword coverage (50 points)
    unique_kw = list(dict.fromkeys(k for k in jd_keywords if k.strip()))
    matched: list[str] = []
    gaps: list[str] = []
    for kw in unique_kw:
        if _term_matches(kw, low, synonyms):
            matched.append(kw)
        else:
            gaps.append(kw)
    if unique_kw:
        keyword_score = round(50.0 * (len(matched) / len(unique_kw)), 1)
    else:
        keyword_score = 40.0

    # 2. Format score (20 points: plain ATS headings, single-column text, reasonable length)
    format_score = 20.0
    if "|" in resume_doc.summary or "\t" in plain:
        format_score -= 5.0
    if len(plain) < 200:
        format_score -= 8.0

    # 3. Section presence (15 points: Summary, Skills, Experience, Education)
    required_sections = ["summary", "skills", "experience", "education"]
    present = sum(1 for sec in required_sections if sec in low)
    section_score = round(15.0 * (present / len(required_sections)), 1)

    # 4. Quantification density (15 points)
    all_bullets = [
        str(b)
        for exp in resume_doc.experience
        if isinstance(exp, dict)
        for b in exp.get("bullets", [])
    ]
    if all_bullets:
        quant_hits = sum(1 for b in all_bullets if _NUMBER_RE.search(b))
        quant_ratio = min(1.0, quant_hits / max(1, min(len(all_bullets), 4)))
        quantification_score = round(15.0 * quant_ratio, 1)
    else:
        quantification_score = 5.0

    total = round(min(100.0, keyword_score + format_score + section_score + quantification_score), 1)
    return AtsEvaluation(
        variant=variant,
        score=total,
        keyword_score=keyword_score,
        format_score=format_score,
        section_score=section_score,
        quantification_score=quantification_score,
        gaps=gaps,
        details={
            "rubric_version": RUBRIC_VERSION,
            "matched_keywords": matched,
            "total_keywords": len(unique_kw),
            "sections_present": present,
        },
    )


def make_ab_resume_variants(
    base_doc: ResumeSectionDoc,
    matched_skills: list[str],
) -> tuple[ResumeSectionDoc, ResumeSectionDoc]:
    """Produce Variant A (achievement-led) and Variant B (skills-led) without altering facts."""
    # Variant A: Prioritize quantified metric bullets first within each role
    exp_a: list[dict[str, Any]] = []
    for exp in base_doc.experience:
        bullets = list(exp.get("bullets", []))
        sorted_a = sorted(
            bullets,
            key=lambda b: (1 if _NUMBER_RE.search(str(b)) else 0),
            reverse=True,
        )
        exp_a.append({**exp, "bullets": sorted_a})

    variant_a = ResumeSectionDoc(
        full_name=base_doc.full_name,
        contact_line=base_doc.contact_line,
        headline=base_doc.headline,
        summary=base_doc.summary,
        skills=base_doc.skills,
        experience=exp_a,
        projects=base_doc.projects,
        education=base_doc.education,
        certifications=base_doc.certifications,
    )

    # Variant B: Skills-led headline & keyword-first bullet ordering
    matched_low = [m.lower() for m in matched_skills]
    exp_b: list[dict[str, Any]] = []
    for exp in base_doc.experience:
        bullets = list(exp.get("bullets", []))
        sorted_b = sorted(
            bullets,
            key=lambda b: sum(1 for m in matched_low if m in str(b).lower()),
            reverse=True,
        )
        exp_b.append({**exp, "bullets": sorted_b})

    skills_lead = f"Core Competencies: {', '.join(base_doc.skills[:8])}. {base_doc.summary}".strip()
    variant_b = ResumeSectionDoc(
        full_name=base_doc.full_name,
        contact_line=base_doc.contact_line,
        headline=f"{base_doc.headline} | Core Stack: {', '.join(matched_skills[:3] or base_doc.skills[:3])}",
        summary=skills_lead,
        skills=base_doc.skills,
        experience=exp_b,
        projects=base_doc.projects,
        education=base_doc.education,
        certifications=base_doc.certifications,
    )
    return variant_a, variant_b


def run_ats_ab_selection(
    db: Session,
    job: Job,
    base_doc: ResumeSectionDoc,
    matched_skills: list[str],
) -> tuple[ResumeSectionDoc, AtsEvaluation]:
    """Evaluate Variants A and B, record AtsReports, and pick the winning variant."""
    var_a, var_b = make_ab_resume_variants(base_doc, matched_skills)
    eval_a = evaluate_resume_ats(var_a, job.keywords_json, variant="A")
    eval_b = evaluate_resume_ats(var_b, job.keywords_json, variant="B")

    now_iso = utc_now_iso()
    for ev in (eval_a, eval_b):
        db.add(
            AtsReport(
                job_id=job.id,
                variant=ev.variant,
                score=ev.score,
                keyword_score=ev.keyword_score,
                format_score=ev.format_score,
                section_score=ev.section_score,
                quantification_score=ev.quantification_score,
                gaps_json=ev.gaps,
                details_json=ev.details,
                evaluated_at=now_iso,
            )
        )

    # Choose higher ATS score; rotate deterministically by job.id on tie
    if eval_b.score > eval_a.score or (eval_b.score == eval_a.score and job.id % 2 == 1):
        winner_doc, winner_eval = var_b, eval_b
    else:
        winner_doc, winner_eval = var_a, eval_a

    job.ats_score = winner_eval.score
    job.resume_variant = winner_eval.variant
    db.flush()
    return winner_doc, winner_eval
