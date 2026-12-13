"""Advancement 2: Public Recruiter & Company Intelligence (Pre-Contact Recon)."""

from __future__ import annotations

import json
import re
from typing import Any

from bs4 import BeautifulSoup
import httpx
from sqlalchemy.orm import Session

from app.agent.tools.fetch import USER_AGENT, WebFetcher
from app.models import Company, CompanyBrief, Job
from app.services.llm_client import LLMClient
from app.utils.time_ist import utc_now_iso

_STACK_KEYWORDS = [
    "Azure OpenAI",
    "Vertex AI",
    "Databricks",
    "Delta Lake",
    "MLflow",
    "GCP",
    "Google Cloud",
    "Azure",
    "AWS",
    "Generative AI",
    "GenAI",
    "LLM",
    "RAG",
    "LangChain",
    "Power BI",
    "SAS",
    "Alteryx",
    "SQL",
    "Snowflake",
    "Kubernetes",
]


def _extract_public_site_snippets(website: str, fetcher: WebFetcher | None) -> tuple[str, list[str]]:
    """Fetch public company homepage/about/news text if allowed by robots.txt."""
    if not website or not website.startswith(("http://", "https://")):
        return "", []
    snippets: list[str] = []
    sources: list[str] = []
    for path in ("", "/about", "/news", "/ai"):
        target = website.rstrip("/") + path
        if fetcher and not fetcher.is_allowed_by_robots(target):
            continue
        try:
            with httpx.Client(timeout=6.0, follow_redirects=True) as client:
                resp = client.get(target, headers={"User-Agent": USER_AGENT})
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            text = " ".join(soup.get_text(" ").split())[:1500]
            if text:
                snippets.append(text)
                sources.append(target)
                if len(sources) >= 2:
                    break
        except Exception:
            continue
    return "\n".join(snippets), sources


def _infer_interview_style(jd_text: str) -> str:
    low = jd_text.lower()
    if any(k in low for k in ("architecture", "system design", "solution architect", "scale")):
        return "system-design heavy"
    if any(k in low for k in ("case study", "take-home", "assignment", "assessment")):
        return "take-home / case study"
    return "panel + domain deep-dive"


def build_and_save_company_brief(
    db: Session,
    job: Job,
    company: Company,
    fetcher: WebFetcher | None = None,
    llm: LLMClient | None = None,
    fetch_web: bool = False,
) -> CompanyBrief:
    """Build a verified public CompanyBrief for a shortlisted job and persist it."""
    existing = db.get(CompanyBrief, job.id)
    if existing is not None:
        return existing

    site_text = ""
    sources = [job.url] if job.url else []
    if fetch_web and company.website:
        site_text, extra_sources = _extract_public_site_snippets(company.website, fetcher)
        sources.extend(extra_sources)

    combined = f"{job.jd_text}\n{site_text}"
    combined_low = combined.lower()
    ai_stack_signals = [
        kw
        for kw in _STACK_KEYWORDS
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(kw.lower())}(?![A-Za-z0-9])", combined_low)
    ]

    interview_style = _infer_interview_style(job.jd_text)
    why_now = f"Hiring {job.title} in {job.location} ({job.work_mode}) via {job.source_portal}"
    stack_phrase = ", ".join(ai_stack_signals[:3]) or "enterprise data and AI"
    hooks = [
        f"{company.name}'s focus on {stack_phrase} for the {job.title} initiative",
    ]
    outreach_angle = (
        f"I noticed {company.name} is scaling {stack_phrase} for {job.title} — "
        f"my recent work leading 2 concurrent production initiatives maps directly to this scope."
    )
    recent_news: list[dict[str, str]] = []

    if llm and llm.is_configured:
        prompt = (
            f"Summarize strictly from the provided JD and public site text (DO NOT invent news or funding).\n"
            f"Company: {company.name}\nRole: {job.title}\n"
            f"JD: {job.jd_text[:1500]}\nPublic site text: {site_text[:1000]}\n"
            "Return JSON with keys: why_now (string), personalization_hooks (list of 1-2 short verified hooks), "
            "outreach_angle (1 sentence)."
        )
        raw = llm.generate("Return strictly valid JSON only; cite only facts in the input.", prompt)
        if raw:
            cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict):
                    if parsed.get("why_now"):
                        why_now = str(parsed["why_now"])
                    if isinstance(parsed.get("personalization_hooks"), list) and parsed["personalization_hooks"]:
                        hooks = [str(h) for h in parsed["personalization_hooks"][:3]]
                    if parsed.get("outreach_angle"):
                        outreach_angle = str(parsed["outreach_angle"])
            except json.JSONDecodeError:
                pass

    brief_json: dict[str, Any] = {
        "company": company.name,
        "ai_stack_signals": ai_stack_signals,
        "recent_news": recent_news,
        "interview_style_signal": interview_style,
        "why_now": why_now,
        "personalization_hooks": hooks,
        "outreach_angle": outreach_angle,
        "sources": [s for s in sources if s],
    }

    brief = CompanyBrief(
        job_id=job.id,
        company_name=company.name,
        brief_json=brief_json,
        fetched_at=utc_now_iso(),
    )
    db.add(brief)
    db.flush()
    return brief
