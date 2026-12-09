"""Job filtering (India scope, seniority, scam, exclusions) and DB deduplication."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.agent.tools.search import JobSearchHit
from app.models import Application, Company, Job, JobStatus
from app.utils.hashing import job_dedupe_key, sha256_text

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


def is_india_location(location: str, work_mode: str = "") -> bool:
    """Verify the role is in India or explicitly India-remote."""
    combined = f"{location} {work_mode}".lower()
    if any(term in combined for term in INDIA_CITIES_AND_TERMS):
        return True
    return "remote" in combined and "india" in combined


def filter_hit_reason(
    hit: JobSearchHit,
    excluded_companies: list[str] | None = None,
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

    if not is_india_location(hit.location, hit.work_mode):
        return f"Outside India scope: {hit.location}"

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
    """Persist a non-duplicate Job hit; returns None if already ingested."""
    source_job_id = hit.resolved_job_id()
    normalized_jd = jd_text.strip() or hit.snippet.strip() or f"{hit.title} at {hit.company}"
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
        url=hit.url or f"urn:jobpilot:{hit.source_portal}:{source_job_id}",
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
