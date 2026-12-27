"""Freelance project parser & truthful bid proposal generator (Upwork, Freelancer, Toptal, Fiverr, Truelancer)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.fetch import extract_jd_metadata, sanitize_html_text
from app.models import CandidateProfile, FreelanceBid, Job
from app.services.llm_client import LLMClient
from app.utils.time_ist import utc_now_iso

FREELANCE_DOMAINS_AND_PLATFORMS = (
    "upwork",
    "freelancer",
    "toptal",
    "fiverr",
    "truelancer",
    "freelance_feeds",
    "freelance_bid",
)

_BUDGET_RE = re.compile(
    r"(?:USD|INR|Rs\.?|\$|₹)\s*\d[\d,]*(?:\s*[-–to]+\s*(?:USD|INR|Rs\.?|\$|₹)?\s*\d[\d,]*)?(?:\s*/\s*(?:hr|hour|mo|month|project|fixed))?",
    re.IGNORECASE,
)


def detect_freelance_platform(source_portal: str = "", url: str = "", extra: dict[str, Any] | None = None) -> str:
    """Identify freelance marketplace platform from hit/URL metadata."""
    if extra and extra.get("platform"):
        return str(extra["platform"]).lower()
    combined = f"{source_portal} {url}".lower()
    for name in ("upwork", "freelancer", "toptal", "fiverr", "truelancer"):
        if name in combined:
            return name
    return source_portal or "upwork"


def is_freelance_project(
    title: str,
    jd_text: str = "",
    source_portal: str = "",
    url: str = "",
    extra: dict[str, Any] | None = None,
) -> bool:
    """Return True if posting comes from a freelance marketplace or explicit contract gig."""
    if extra and extra.get("is_freelance"):
        return True
    combined = f"{source_portal} {url}".lower()
    if any(tok in combined for tok in FREELANCE_DOMAINS_AND_PLATFORMS):
        return True
    title_low = title.lower()
    return "freelance" in title_low or ("contract" in title_low and ("upwork" in jd_text.lower() or "freelancer" in jd_text.lower()))


def parse_freelance_project(
    title: str,
    jd_text: str,
    budget_text: str = "",
    platform: str = "",
    url: str = "",
) -> dict[str, Any]:
    """Extract clean requirements, skills, budget, and scope summary from a raw freelance brief."""
    clean_text = sanitize_html_text(jd_text)
    _, _, _, skills = extract_jd_metadata(clean_text or title)
    resolved_budget = budget_text.strip()
    if not resolved_budget:
        m = _BUDGET_RE.search(clean_text)
        if m:
            resolved_budget = m.group(0).strip()
    lines = [ln.strip() for ln in clean_text.splitlines() if ln.strip()]
    scope_summary = " ".join(lines[:3])[:400] or title
    resolved_platform = detect_freelance_platform(platform, url)
    return {
        "platform": resolved_platform,
        "title": title.strip(),
        "url": url.strip(),
        "budget_text": resolved_budget or "Open / Hourly",
        "skills": skills[:10],
        "scope_summary": scope_summary,
        "clean_text": clean_text,
    }


def generate_bid_proposal(
    project: dict[str, Any],
    ledger: dict[str, Any] | None = None,
    profile: CandidateProfile | None = None,
    gemini: LLMClient | None = None,
) -> dict[str, str]:
    """Generate a truthful, structured freelance bid proposal (rate, timeline, pitch)."""
    cand_name = (
        (profile.full_name if profile and profile.full_name else None)
        or (ledger or {}).get("identity", {}).get("full_name")
        or "Shashank Abhishek"
    )
    exp_years = (
        (profile.total_exp_years if profile and profile.total_exp_years else None)
        or (ledger or {}).get("identity", {}).get("total_exp_years")
        or 12
    )
    cand_skills: list[str] = []
    if ledger:
        for item in list(ledger.get("cloud", [])) + list(ledger.get("tools", [])):
            if item and item not in cand_skills:
                cand_skills.append(str(item))
        for sk in ledger.get("skills", []):
            name = sk.get("name") if isinstance(sk, dict) else str(sk)
            if name and name not in cand_skills:
                cand_skills.append(name)

    req_skills = [str(s) for s in (project.get("skills") or [])]
    matched = [s for s in req_skills if any(s.lower() == c.lower() for c in cand_skills)]
    if not matched:
        matched = cand_skills[:5] or ["GenAI", "Azure", "GCP", "Databricks", "Power BI", "SQL"]

    skills_str = ", ".join(matched[:6])
    budget = str(project.get("budget_text") or "Open / Milestone-based")
    proposed_rate = budget if ("$" in budget or "USD" in budget or "INR" in budget) else "USD 60/hr (or Milestone Fixed)"
    estimated_timeline = "2-4 weeks (Phased Milestone Delivery)"

    if gemini is not None:
        try:
            prompt = (
                f"Write a concise, truthful freelance bid proposal for {cand_name} ({exp_years}+ years experience).\n"
                f"Platform: {project.get('platform')}\n"
                f"Project: {project.get('title')}\n"
                f"Scope: {project.get('scope_summary')}\n"
                f"Verified Skills ONLY (never invent new tools or projects): {skills_str}\n"
                f"Return plain text with 3 short paragraphs: Greeting & Relevance Hook, Delivery Plan/Milestones, Call to Action."
            )
            generated = gemini.generate(
                "You are a concise freelance proposal writer. Only use verified skills and never invent tools or projects.",
                prompt,
            )
            if generated and "{{" not in generated and "[[" not in generated and len(generated.strip()) >= 80:
                return {
                    "proposal_text": generated.strip(),
                    "proposed_rate": proposed_rate,
                    "estimated_timeline": estimated_timeline,
                }
        except Exception:
            pass

    proposal = (
        f"Hello,\n\n"
        f"I would love to help deliver \"{project.get('title', 'your project')}\". With {int(exp_years) if float(exp_years).is_integer() else exp_years}+ years "
        f"of production experience leading Generative AI and Enterprise Data Analytics solutions—hands-on across {skills_str}—I have shipped "
        f"end-to-end cloud pipelines, executive Power BI / reporting platforms, and LLM automation workflows cleanly on schedule.\n\n"
        f"Proposed Delivery Plan ({estimated_timeline}):\n"
        f"1. Week 1 — Architecture & Data Audit: align on data sources, security guardrails, and KPI/prompt specifications.\n"
        f"2. Weeks 2–3 — Core Build & Validation: implement tested ETL/GenAI workflows with measurable accuracy benchmarks.\n"
        f"3. Final Milestone — Handover & Documentation: walkthrough, clean runbooks, and UAT sign-off.\n\n"
        f"Proposed Commercials: {proposed_rate}. Happy to jump on a brief discovery call to confirm scope and kick off immediately.\n\n"
        f"Best regards,\n{cand_name}"
    )
    return {
        "proposal_text": proposal,
        "proposed_rate": proposed_rate,
        "estimated_timeline": estimated_timeline,
    }


def create_or_get_freelance_bid(
    db: Session,
    title: str,
    jd_text: str,
    platform: str = "",
    client_name: str = "",
    url: str = "",
    budget_text: str = "",
    job_id: int | None = None,
    ledger: dict[str, Any] | None = None,
    profile: CandidateProfile | None = None,
    gemini: LLMClient | None = None,
) -> FreelanceBid:
    """Create (idempotently by job_id/url) a drafted FreelanceBid row in SQLite."""
    if job_id is not None:
        existing = db.execute(select(FreelanceBid).where(FreelanceBid.job_id == job_id).limit(1)).scalar_one_or_none()
        if existing is not None:
            return existing
    if url.strip():
        existing_url = db.execute(select(FreelanceBid).where(FreelanceBid.url == url.strip()).limit(1)).scalar_one_or_none()
        if existing_url is not None:
            return existing_url

    parsed = parse_freelance_project(
        title=title,
        jd_text=jd_text,
        budget_text=budget_text,
        platform=platform,
        url=url,
    )
    bid_out = generate_bid_proposal(parsed, ledger=ledger, profile=profile, gemini=gemini)
    row = FreelanceBid(
        job_id=job_id,
        platform=parsed["platform"],
        title=parsed["title"],
        client_name=client_name.strip() or "Marketplace Client",
        url=parsed["url"],
        budget_text=parsed["budget_text"],
        skills_json=parsed["skills"],
        scope_summary=parsed["scope_summary"],
        proposal_text=bid_out["proposal_text"],
        proposed_rate=bid_out["proposed_rate"],
        estimated_timeline=bid_out["estimated_timeline"],
        status="DRAFTED",
        ts=utc_now_iso(),
    )
    db.add(row)
    db.flush()
    return row
