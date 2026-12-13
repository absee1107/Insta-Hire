"""Phase 4 compliant HR/recruiter contact discovery (no unverified guessing)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.fetch import USER_AGENT
from app.models import Company, ConfidenceLevel, Contact

_EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
_RECRUITER_NAME_RE = re.compile(
    r"(?:Recruiter|HR|Talent Acquisition|Hiring Manager|Contact)\s*[:\-]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
)
_GENERIC_PREFIXES = ("careers@", "hr@", "talent@", "jobs@", "recruitment@", "recruiting@", "hiring@")
_IGNORED_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "mailer-daemon@", "privacy@", "support@")


@dataclass
class DiscoveredContact:
    """Candidate recruiter/HR email discovery outcome."""

    name: str
    title: str
    email: str
    source_url: str
    source_type: str
    confidence: ConfidenceLevel


@dataclass
class RecruiterEmailResult:
    """Compliant HR email resolution result with Needs_Manual_Review_Email status when absent."""

    email: str | None
    recruiter_name: str
    source_url: str
    confidence: ConfidenceLevel
    status: str  # FOUND | Needs_Manual_Review_Email
    contact: DiscoveredContact | None = None


def _is_ignored_email(email: str) -> bool:
    low = email.lower().strip()
    return any(low.startswith(prefix) for prefix in _IGNORED_PREFIXES)


def find_recruiter_email(
    jd_text: str,
    company_domain: str = "",
    job_url: str = "",
    company_website: str = "",
    fetch_company_site: bool = True,
    company_name: str = "",
    web_search_fn: Callable[[str], str] | None = None,
) -> RecruiterEmailResult:
    """Discover verified public HR/recruiter email; never fabricate firstname.lastname guesses."""
    jd_emails = [e.lower() for e in _EMAIL_RE.findall(jd_text) if not _is_ignored_email(e)]
    recruiter_match = _RECRUITER_NAME_RE.search(jd_text)
    recruiter_name = recruiter_match.group(1) if recruiter_match else ""

    # 1. Direct JD scan -> HIGH confidence
    if jd_emails:
        chosen = next((e for e in jd_emails if not any(e.startswith(g) for g in _GENERIC_PREFIXES)), jd_emails[0])
        dc = DiscoveredContact(
            name=recruiter_name,
            title="Recruiter / Hiring Contact",
            email=chosen,
            source_url=job_url,
            source_type="jd",
            confidence=ConfidenceLevel.HIGH,
        )
        return RecruiterEmailResult(
            email=chosen,
            recruiter_name=recruiter_name,
            source_url=job_url,
            confidence=ConfidenceLevel.HIGH,
            status="FOUND",
            contact=dc,
        )

    # 2. Official company /careers or /contact page scan
    site_emails: list[str] = []
    site_url = company_website.strip()
    if not site_url and company_domain.strip():
        site_url = f"https://{company_domain.strip().lstrip('https://').lstrip('http://')}"
    if fetch_company_site and site_url.startswith(("http://", "https://")):
        for suffix in ("", "/careers", "/contact"):
            target = site_url.rstrip("/") + suffix
            try:
                with httpx.Client(timeout=8.0, follow_redirects=True) as client:
                    resp = client.get(target, headers={"User-Agent": USER_AGENT})
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    found = _EMAIL_RE.findall(soup.get_text(" "))
                    site_emails.extend(e.lower() for e in found if not _is_ignored_email(e))
                    if site_emails:
                        site_url = target
                        break
            except Exception:
                continue

    site_emails = sorted(set(site_emails))
    official_career = [e for e in site_emails if any(e.startswith(g) for g in _GENERIC_PREFIXES)]
    if official_career:
        chosen = official_career[0]
        dc = DiscoveredContact(
            name=recruiter_name,
            title="Talent Acquisition",
            email=chosen,
            source_url=site_url,
            source_type="company_site",
            confidence=ConfidenceLevel.HIGH,
        )
        return RecruiterEmailResult(
            email=chosen,
            recruiter_name=recruiter_name,
            source_url=site_url,
            confidence=ConfidenceLevel.HIGH,
            status="FOUND",
            contact=dc,
        )

    if site_emails:
        chosen = site_emails[0]
        dc = DiscoveredContact(
            name=recruiter_name,
            title="Hiring Team",
            email=chosen,
            source_url=site_url,
            source_type="generic_company",
            confidence=ConfidenceLevel.MEDIUM,
        )
        return RecruiterEmailResult(
            email=chosen,
            recruiter_name=recruiter_name,
            source_url=site_url,
            confidence=ConfidenceLevel.MEDIUM,
            status="FOUND",
            contact=dc,
        )

    # 3. Public web search fallback (extract ONLY explicitly published emails, never guess)
    if web_search_fn is not None and (company_name or company_domain):
        target_label = company_name.strip() or company_domain.strip()
        try:
            search_blob = web_search_fn(f'"{target_label}" ("hr@" OR "careers@" OR "recruiter email")') or ""
            web_emails = sorted({e.lower() for e in _EMAIL_RE.findall(search_blob) if not _is_ignored_email(e)})
            if web_emails:
                chosen = next((e for e in web_emails if any(e.startswith(g) for g in _GENERIC_PREFIXES)), web_emails[0])
                dc = DiscoveredContact(
                    name=recruiter_name,
                    title="Public Web Search Contact",
                    email=chosen,
                    source_url=job_url or site_url,
                    source_type="public_web_search",
                    confidence=ConfidenceLevel.MEDIUM,
                )
                return RecruiterEmailResult(
                    email=chosen,
                    recruiter_name=recruiter_name,
                    source_url=job_url or site_url,
                    confidence=ConfidenceLevel.MEDIUM,
                    status="FOUND",
                    contact=dc,
                )
        except Exception:
            pass

    # 4. Strict No-Guessing rule: do NOT fabricate firstname.lastname@domain
    return RecruiterEmailResult(
        email=None,
        recruiter_name=recruiter_name,
        source_url="",
        confidence=ConfidenceLevel.NONE,
        status="Needs_Manual_Review_Email",
        contact=None,
    )


def discover_contact_for_job(
    jd_text: str,
    job_url: str,
    company: Company,
    fetch_company_site: bool = True,
    web_search_fn: Callable[[str], str] | None = None,
) -> DiscoveredContact | None:
    """Discover public HR/recruiter email cleanly without guessing unverified addresses."""
    domain = company.domain or (urlparse(company.website).netloc.lower().removeprefix("www.") if company.website else "")
    res = find_recruiter_email(
        jd_text=jd_text,
        company_domain=domain,
        job_url=job_url,
        company_website=company.website,
        fetch_company_site=fetch_company_site,
        company_name=company.name,
        web_search_fn=web_search_fn,
    )
    return res.contact


def upsert_contact(
    db: Session,
    company_id: int,
    discovered: DiscoveredContact,
) -> Contact:
    """Insert or return existing Contact row without overriding bounced invalid flags."""
    existing = db.execute(
        select(Contact).where(Contact.email == discovered.email.lower())
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    contact = Contact(
        company_id=company_id,
        name=discovered.name,
        title=discovered.title,
        email=discovered.email.lower(),
        source_url=discovered.source_url,
        source_type=discovered.source_type,
        confidence=discovered.confidence,
        is_valid=True,
    )
    db.add(contact)
    db.flush()
    return contact
