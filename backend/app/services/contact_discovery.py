"""Phase 4 compliant HR/recruiter contact discovery (no unverified guessing)."""

from __future__ import annotations

import logging
import re
import socket
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import quote, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.fetch import USER_AGENT
from app.models import Company, ConfidenceLevel, Contact

_EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_WHOIS_SERVER_RE = re.compile(r"^whois:\s*(\S+)", re.IGNORECASE | re.MULTILINE)
_RECRUITER_NAME_RE = re.compile(
    r"(?:Recruiter|HR|Talent Acquisition|Hiring Manager|Contact)\s*[:\-]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
)
_GENERIC_PREFIXES = ("careers@", "hr@", "talent@", "jobs@", "recruitment@", "recruiting@", "hiring@")
_IGNORED_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "mailer-daemon@", "privacy@", "support@")
logger = logging.getLogger(__name__)


def build_public_contact_search(
    provider_name: str,
    api_key: str,
    google_cse_cx: str,
) -> Callable[[str], dict[str, str]] | None:
    """Build a Google CSE email search adapter when both credentials are configured."""
    if (
        provider_name.strip().lower() != "google_cse"
        or not api_key.strip()
        or not google_cse_cx.strip()
    ):
        return None

    from app.agent.tools.search import GoogleCseSearchProvider

    provider = GoogleCseSearchProvider(api_key=api_key, cx=google_cse_cx)

    def search(query: str) -> dict[str, str]:
        try:
            hits = provider.search(query, location="India", recency_days=365)
        except httpx.HTTPError as exc:
            logger.warning("Public recruiter email search failed: %s", exc)
            return {"text": "", "url": ""}
        for hit in hits:
            result_text = f"{hit.title}\n{hit.snippet}"
            if _EMAIL_RE.search(result_text) and hit.url.startswith(("https://", "http://")):
                return {"text": result_text, "url": hit.url}
        return {"text": "", "url": ""}

    return search


def _whois_query(server: str, query: str) -> str:
    with socket.create_connection((server, 43), timeout=3.0) as connection:
        connection.settimeout(3.0)
        connection.sendall(f"{query}\r\n".encode("ascii"))
        chunks: list[bytes] = []
        size = 0
        while size < 128_000:
            chunk = connection.recv(min(8192, 128_000 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    return b"".join(chunks).decode("utf-8", errors="replace")


@lru_cache(maxsize=256)
def _lookup_domain_whois(domain: str) -> str:
    """Fetch public WHOIS data through the IANA TLD referral with bounded I/O."""
    tld = domain.rsplit(".", 1)[-1]
    referral = _whois_query("whois.iana.org", tld)
    match = _WHOIS_SERVER_RE.search(referral)
    if not match:
        return ""
    return _whois_query(match.group(1), domain)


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
    """Compliant HR email resolution result with Needs_Manual_Email when absent."""

    email: str | None
    recruiter_name: str
    source_url: str
    confidence: ConfidenceLevel
    status: str  # FOUND | Needs_Manual_Email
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
    web_search_fn: Callable[[str], str | dict[str, str]] | None = None,
    whois_lookup_fn: Callable[[str], str | dict[str, str]] | None = None,
    enable_whois: bool = False,
) -> RecruiterEmailResult:
    """Discover verified public HR/recruiter email; never fabricate firstname.lastname guesses."""
    jd_emails = [e.lower() for e in _EMAIL_RE.findall(jd_text) if not _is_ignored_email(e)]
    recruiter_match = _RECRUITER_NAME_RE.search(jd_text)
    recruiter_name = recruiter_match.group(1) if recruiter_match else ""

    # 1. Direct JD scan -> HIGH confidence
    if jd_emails and urlparse(job_url).scheme in {"http", "https"} and urlparse(job_url).netloc:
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
        domain = company_domain.strip()
        if not domain.startswith(("http://", "https://")):
            domain = f"https://{domain}"
        site_url = domain
    elif site_url and not site_url.startswith(("http://", "https://")):
        site_url = f"https://{site_url}"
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
                        site_url = str(resp.url)
                        break
            except httpx.HTTPError as exc:
                logger.warning("Could not inspect company contact page %s: %s", target, exc)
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
        domain_query = company_domain.strip()
        if domain_query:
            query = (
                f'"@{domain_query}" ("hiring" OR "recruiter" OR "talent") '
                f'OR site:{domain_query} ("email" OR "contact" OR "HR")'
            )
        else:
            query = f'"{target_label}" ("hiring" OR "recruiter" OR "talent") email'
        result = web_search_fn(query)
        if isinstance(result, dict):
            search_blob = result.get("text", "")
            result_url = result.get("url", "").strip()
        else:
            search_blob = result or ""
            result_urls = _URL_RE.findall(search_blob)
            result_url = result_urls[0].rstrip(".,;") if len(result_urls) == 1 else ""
        web_emails = sorted({e.lower() for e in _EMAIL_RE.findall(search_blob) if not _is_ignored_email(e)})
        if web_emails and result_url.startswith(("https://", "http://")):
            chosen = next((e for e in web_emails if any(e.startswith(g) for g in _GENERIC_PREFIXES)), web_emails[0])
            dc = DiscoveredContact(
                name=recruiter_name,
                title="Public Web Search Contact",
                email=chosen,
                source_url=result_url,
                source_type="public_web_search",
                confidence=ConfidenceLevel.MEDIUM,
            )
            return RecruiterEmailResult(
                email=chosen,
                recruiter_name=recruiter_name,
                source_url=result_url,
                confidence=ConfidenceLevel.MEDIUM,
                status="FOUND",
                contact=dc,
            )

    # 4. Public WHOIS registration lookup (low confidence; never suitable for auto-send).
    domain = company_domain.strip().lower()
    if domain.startswith(("http://", "https://")):
        domain = urlparse(domain).hostname or ""
    else:
        domain = domain.split("/", 1)[0]
    domain = domain.removeprefix("www.")
    if not domain and site_url:
        domain = urlparse(site_url).netloc.lower().removeprefix("www.")
    if domain and "." in domain and (whois_lookup_fn is not None or enable_whois):
        try:
            result = whois_lookup_fn(domain) if whois_lookup_fn else _lookup_domain_whois(domain)
        except OSError as exc:
            logger.warning("WHOIS lookup failed for %s: %s", domain, exc)
            result = ""
        if isinstance(result, dict):
            whois_blob = result.get("text", "")
            whois_url = result.get("url", "").strip()
        else:
            whois_blob = result
            whois_url = ""
        whois_emails = sorted(
            {e.lower() for e in _EMAIL_RE.findall(whois_blob) if not _is_ignored_email(e)}
        )
        if whois_emails:
            chosen = whois_emails[0]
            source_url = (
                whois_url
                if whois_url.startswith(("https://", "http://"))
                else f"https://lookup.icann.org/en/lookup?name={quote(domain)}"
            )
            dc = DiscoveredContact(
                name=recruiter_name,
                title="Public WHOIS Registrant Contact",
                email=chosen,
                source_url=source_url,
                source_type="whois",
                confidence=ConfidenceLevel.LOW,
            )
            return RecruiterEmailResult(
                email=chosen,
                recruiter_name=recruiter_name,
                source_url=source_url,
                confidence=ConfidenceLevel.LOW,
                status="FOUND",
                contact=dc,
            )

    # 5. Strict No-Guessing rule: do NOT fabricate firstname.lastname@domain
    return RecruiterEmailResult(
        email=None,
        recruiter_name=recruiter_name,
        source_url="",
        confidence=ConfidenceLevel.NONE,
        status="Needs_Manual_Email",
        contact=None,
    )


def discover_contact_for_job(
    jd_text: str,
    job_url: str,
    company: Company,
    fetch_company_site: bool = True,
    web_search_fn: Callable[[str], str | dict[str, str]] | None = None,
    enable_whois: bool = False,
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
        enable_whois=enable_whois,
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
