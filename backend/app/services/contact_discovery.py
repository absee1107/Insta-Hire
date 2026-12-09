"""Phase 4 public HR/recruiter contact discovery and confidence grading."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.fetch import USER_AGENT
from app.models import Company, ConfidenceLevel, Contact

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_RECRUITER_NAME_RE = re.compile(
    r"(?:Recruiter|HR|Talent Acquisition|Hiring Manager|Contact)\s*[:\-]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
)
_GENERIC_PREFIXES = ("careers@", "hr@", "talent@", "jobs@", "recruitment@", "hiring@")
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


def _is_ignored_email(email: str) -> bool:
    low = email.lower().strip()
    return any(low.startswith(prefix) for prefix in _IGNORED_PREFIXES)


def _derive_pattern_email(recruiter_name: str, public_examples: list[str], domain: str) -> str | None:
    """Infer corporate email ONLY if >=2 public examples establish the same local pattern."""
    parts = [re.sub(r"[^a-z]", "", p.lower()) for p in recruiter_name.split()]
    if len(parts) < 2 or not domain:
        return None
    first, last = parts[0], parts[-1]
    domain_examples = [e.lower() for e in public_examples if e.lower().endswith(f"@{domain.lower()}")]
    personal_examples = [
        e for e in domain_examples if not any(e.startswith(gp) for gp in _GENERIC_PREFIXES)
    ]
    if len(personal_examples) < 2:
        return None

    dot_count = sum(1 for e in personal_examples if "." in e.split("@")[0])
    if dot_count >= 2:
        return f"{first}.{last}@{domain.lower()}"
    return None


def discover_contact_for_job(
    jd_text: str,
    job_url: str,
    company: Company,
    fetch_company_site: bool = True,
) -> DiscoveredContact | None:
    """Discover public HR/recruiter email following Phase 4 preference order (a)-(d)."""
    jd_emails = [e.lower() for e in _EMAIL_RE.findall(jd_text) if not _is_ignored_email(e)]
    recruiter_match = _RECRUITER_NAME_RE.search(jd_text)
    recruiter_name = recruiter_match.group(1) if recruiter_match else ""

    # (a) Email explicitly stated in the JD -> HIGH
    if jd_emails:
        chosen = next((e for e in jd_emails if not any(e.startswith(g) for g in _GENERIC_PREFIXES)), jd_emails[0])
        return DiscoveredContact(
            name=recruiter_name,
            title="Recruiter / Hiring Contact",
            email=chosen,
            source_url=job_url,
            source_type="jd",
            confidence=ConfidenceLevel.HIGH,
        )

    # Try fetching official company careers/contact page if website known
    site_emails: list[str] = []
    site_url = company.website.strip()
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
    domain = company.domain or (urlparse(company.website).netloc.lower().removeprefix("www.") if company.website else "")

    # (b) Official careers/recruitment email on company's own site -> HIGH
    official_career = [e for e in site_emails if any(e.startswith(g) for g in _GENERIC_PREFIXES)]
    if official_career:
        return DiscoveredContact(
            name=recruiter_name,
            title="Talent Acquisition",
            email=official_career[0],
            source_url=site_url,
            source_type="company_site",
            confidence=ConfidenceLevel.HIGH,
        )

    # (c) Named recruiter + >=2 public examples establishing company email pattern -> MEDIUM
    if recruiter_name and domain:
        patterned = _derive_pattern_email(recruiter_name, site_emails, domain)
        if patterned:
            return DiscoveredContact(
                name=recruiter_name,
                title="Recruiter",
                email=patterned,
                source_url=site_url or job_url,
                source_type="pattern",
                confidence=ConfidenceLevel.MEDIUM,
            )

    # (d) Generic official mailbox found on company site -> MEDIUM
    if site_emails:
        return DiscoveredContact(
            name="",
            title="Hiring Team",
            email=site_emails[0],
            source_url=site_url,
            source_type="generic_company",
            confidence=ConfidenceLevel.MEDIUM,
        )

    return None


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
