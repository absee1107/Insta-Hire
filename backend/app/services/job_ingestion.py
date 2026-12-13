"""Job filtering (India scope, seniority, scam, exclusions) and DB deduplication."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.agent.tools.fetch import sanitize_html_text
from app.agent.tools.search import JobSearchHit
from app.models import Application, Company, Job, JobStatus
from app.utils.hashing import job_dedupe_key, sha256_text

logger = logging.getLogger(__name__)

INDIA_CITIES_AND_TERMS = {
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "gurugram",
    "gurgaon",
    "noida",
    "mumbai",
    "chennai",
    "kolkata",
    "delhi",
    "ncr",
    "ahmedabad",
    "kochi",
}

JUNIOR_TITLE_TOKENS = ("intern", "trainee", "fresher", "junior", "entry level", "graduate")
SENIOR_TITLE_TOKENS = ("lead", "manager", "principal", "architect", "head", "director", "staff")
SCAM_SIGNALS = ("pay a fee", "registration fee", "security deposit", "whatsapp only", "whatsapp-only")


_NON_REMOTE_FOREIGN_RE = re.compile(
    r"\b(?:on-?site|hybrid|us[\s\-]?only|usa[\s\-]?only|united states only|uk[\s\-]?only|"
    r"eu[\s\-]?only|europe only|canada only|australia only|us citizen|work authorization in the us)\b",
    re.IGNORECASE,
)
_FOREIGN_LOCATION_RE = re.compile(
    r"\b(?:usa|united states|u\.s\.|united kingdom|london|berlin|germany|france|europe|"
    r"canada|toronto|australia|sydney|new york|austin|san francisco|california|texas)\b",
    re.IGNORECASE,
)


def is_india_or_global_remote(
    location: str,
    work_mode: str = "",
    allow_global_remote: bool = True,
) -> bool:
    """Verify job is in India OR explicitly Global Remote (excluding non-remote foreign jobs)."""
    combined = f"{location} {work_mode}".lower()
    if any(term in combined for term in INDIA_CITIES_AND_TERMS):
        return True
    if not allow_global_remote:
        return False
    is_remote = any(tok in combined for tok in ("remote", "anywhere", "worldwide", "global", "work from home", "wfh"))
    if not is_remote:
        return False
    if _NON_REMOTE_FOREIGN_RE.search(combined):
        return False
    if _FOREIGN_LOCATION_RE.search(location) and not any(
        tok in combined for tok in ("worldwide", "anywhere", "global", "india")
    ):
        return False
    return True


def is_india_location(location: str, work_mode: str = "") -> bool:
    """Verify the role is in India or explicitly India-remote."""
    return is_india_or_global_remote(location, work_mode, allow_global_remote=False)


_AGO_RE = re.compile(r"(\d+)\s+(hour|day|week|month)s?\s+ago", re.IGNORECASE)


def parse_posted_age_days(posted_at: str | None, jd_text: str = "") -> int | None:
    """Estimate posting age in days from posted_at timestamp/relative string or JD text."""
    for candidate in (posted_at or "", jd_text[:500]):
        text = candidate.strip()
        if not text:
            continue
        low = text.lower()
        if any(w in low for w in ("just posted", "today", "hours ago")):
            return 0
        m = _AGO_RE.search(low)
        if m:
            n = int(m.group(1))
            unit = m.group(2).lower()
            if unit == "hour":
                return 0 if n < 24 else n // 24
            if unit == "day":
                return n
            if unit == "week":
                return n * 7
            if unit == "month":
                return n * 30
        if text.isdigit() and len(text) >= 10:
            try:
                dt = datetime.fromtimestamp(int(text), tz=UTC)
                return max(0, (datetime.now(UTC) - dt).days)
            except ValueError:
                pass
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return max(0, (datetime.now(UTC) - dt).days)
        except ValueError:
            pass
        try:
            dt = parsedate_to_datetime(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return max(0, (datetime.now(UTC) - dt).days)
        except Exception:
            pass
    return None


def is_within_recency(hit: JobSearchHit, recency_days: int) -> bool:
    """Return True if posting age is unknown or within recency_days (1, 3, or 7)."""
    age = parse_posted_age_days(hit.posted_at, hit.jd_text or hit.snippet)
    if age is None:
        return True
    return age <= max(1, recency_days)


def filter_hit_reason(
    hit: JobSearchHit,
    excluded_companies: list[str] | None = None,
    allow_global_remote: bool = True,
) -> str | None:
    """Return a skip reason if a hit violates Phase 2.4 filters, else None."""
    company = hit.company.strip()
    title = hit.title.strip()
    if not company or company.lower() == "unknown":
        return "Missing company name (possible low-quality/scam posting)"
    if not title:
        return "Missing job title"

    excluded = {c.strip().lower() for c in (excluded_companies or []) if c.strip()}
    if company.lower() in excluded or any(ex in company.lower() for ex in excluded):
        return "Excluded company / current employer"

    if not is_india_or_global_remote(hit.location, hit.work_mode, allow_global_remote=allow_global_remote):
        return f"Outside India/Global-Remote scope: {hit.location}"

    title_low = title.lower()
    if any(tok in title_low for tok in JUNIOR_TITLE_TOKENS) and not any(
        tok in title_low for tok in SENIOR_TITLE_TOKENS
    ):
        return f"Below target seniority: {title}"

    body_low = f"{hit.snippet} {hit.jd_text}".lower()
    if any(sig in body_low for sig in SCAM_SIGNALS):
        return "Scam signal detected in posting"

    return None


def is_duplicate_job(
    db: Session,
    source_portal: str,
    source_job_id: str,
    url: str,
    jd_hash: str,
    dedupe_key: str,
) -> bool:
    """Return True if job exists by portal+id, URL, jd_hash, or dedupe_key (or applied in 90d)."""
    existing = db.execute(
        select(Job).where(
            or_(
                (Job.source_portal == source_portal) & (Job.source_job_id == source_job_id),
                Job.url == url,
                Job.jd_hash == jd_hash,
                Job.dedupe_key == dedupe_key,
            )
        ).limit(1)
    ).scalar_one_or_none()
    if existing is not None:
        return True

    cutoff = (datetime.now(UTC) - timedelta(days=90)).isoformat()
    recent_app = db.execute(
        select(Application)
        .join(Job, Application.job_id == Job.id)
        .where(Job.dedupe_key == dedupe_key, Application.created_at >= cutoff)
        .limit(1)
    ).scalar_one_or_none()
    return recent_app is not None


def get_or_create_company(
    db: Session,
    name: str,
    website: str = "",
    domain: str = "",
    industry: str = "",
) -> Company:
    """Fetch existing Company by normalized name/domain or create one."""
    clean_name = name.strip()
    resolved_domain = domain.strip().lower()
    if not resolved_domain and website:
        resolved_domain = urlparse(website).netloc.lower().removeprefix("www.")

    existing = db.execute(
        select(Company).where(Company.name == clean_name, Company.domain == resolved_domain)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    by_name = db.execute(select(Company).where(Company.name == clean_name)).scalar_one_or_none()
    if by_name is not None:
        if resolved_domain and not by_name.domain:
            by_name.domain = resolved_domain
        return by_name

    company = Company(
        name=clean_name,
        domain=resolved_domain,
        website=website,
        industry=industry,
    )
    db.add(company)
    db.flush()
    return company


def ingest_job_hit(
    db: Session,
    hit: JobSearchHit,
    jd_text: str,
    keywords: list[str],
    exp_min: int | None = None,
    exp_max: int | None = None,
    status: JobStatus = JobStatus.NEW,
) -> Job | None:
    """Persist a traceable, non-duplicate Job hit; skip hits without a public source URL."""
    parsed_url = urlparse(hit.url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        logger.warning(
            "Skipped %s job hit from %s because it has no public source URL.",
            hit.title,
            hit.source_portal,
        )
        return None

    source_job_id = hit.resolved_job_id()
    raw_jd = jd_text.strip() or hit.snippet.strip() or f"{hit.title} at {hit.company}"
    normalized_jd = sanitize_html_text(raw_jd) or f"{hit.title} at {hit.company}"
    jd_hash = sha256_text(normalized_jd)
    d_key = job_dedupe_key(hit.company, hit.title, hit.location)

    if is_duplicate_job(
        db=db,
        source_portal=hit.source_portal,
        source_job_id=source_job_id,
        url=hit.url,
        jd_hash=jd_hash,
        dedupe_key=d_key,
    ):
        return None

    company = get_or_create_company(
        db=db,
        name=hit.company,
        website=hit.company_website,
        domain=hit.company_domain,
        industry=hit.industry,
    )
    job = Job(
        source_portal=hit.source_portal,
        source_job_id=source_job_id,
        url=hit.url,
        company_id=company.id,
        title=hit.title.strip(),
        location=hit.location.strip(),
        work_mode=hit.work_mode.strip() or "Hybrid",
        exp_min=exp_min if exp_min is not None else hit.exp_min,
        exp_max=exp_max if exp_max is not None else hit.exp_max,
        salary_text=hit.salary_text,
        posted_at=hit.posted_at,
        apply_method=hit.apply_method,
        jd_text=normalized_jd,
        jd_hash=jd_hash,
        keywords_json=keywords,
        dedupe_key=d_key,
        status=status,
    )
    db.add(job)
    db.flush()
    return job
