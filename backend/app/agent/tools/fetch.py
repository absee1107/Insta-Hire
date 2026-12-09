"""Robots-compliant public web fetcher and JD attribute extractor."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_EXP_RANGE_RE = re.compile(r"(\d{1,2})\s*(?:-|to|–)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.I)
_EXP_MIN_RE = re.compile(r"(\d{1,2})\s*\+\s*(?:years?|yrs?)", re.I)
_CAPTCHA_MARKERS = ("captcha", "verify you are human", "cloudflare", "access denied", "enable javascript")

USER_AGENT = "JobPilotBot/1.0 (+public-careers-research)"


@dataclass
class FetchedJobPage:
    """Structured extraction result from a public JD webpage or fallback text."""

    url: str
    jd_text: str
    emails_found: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    exp_min: int | None = None
    exp_max: int | None = None
    blocked: bool = False
    block_reason: str = ""


def extract_jd_metadata(text: str) -> tuple[list[str], int | None, int | None, list[str]]:
    """Extract emails, experience bounds, and ATS keywords from JD text."""
    emails = sorted({e.lower() for e in _EMAIL_RE.findall(text)})
    exp_min: int | None = None
    exp_max: int | None = None

    range_match = _EXP_RANGE_RE.search(text)
    if range_match:
        exp_min = int(range_match.group(1))
        exp_max = int(range_match.group(2))
    else:
        min_match = _EXP_MIN_RE.search(text)
        if min_match:
            exp_min = int(min_match.group(1))

    candidate_keywords = [
        "Generative AI",
        "GenAI",
        "LLM",
        "RAG",
        "Azure OpenAI",
        "Vertex AI",
        "GCP",
        "Google Cloud",
        "Azure",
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
        "BigQuery",
        "Snowflake",
        "MLOps",
    ]
    lowered = text.lower()
    keywords = [
        kw
        for kw in candidate_keywords
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(kw.lower())}(?![A-Za-z0-9])", lowered)
    ]
    return emails, exp_min, exp_max, keywords


class WebFetcher:
    """Public web page fetcher enforcing robots.txt and never bypassing auth/CAPTCHA."""

    def __init__(self, timeout: float = 12.0) -> None:
        self._timeout = timeout
        self._robots_cache: dict[str, RobotFileParser] = {}

    def is_allowed_by_robots(self, url: str) -> bool:
        """Check robots.txt for the target URL; allow if robots.txt is absent/404."""
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"
        rp = self._robots_cache.get(origin)
        if rp is None:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                with httpx.Client(timeout=5.0, follow_redirects=True) as client:
                    resp = client.get(robots_url, headers={"User-Agent": USER_AGENT})
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                else:
                    rp.parse(["User-agent: *", "Allow: /"])
            except Exception:
                rp.parse(["User-agent: *", "Allow: /"])
            self._robots_cache[origin] = rp
        return rp.can_fetch(USER_AGENT, url)

    def fetch_jd(self, url: str, fallback_text: str = "") -> FetchedJobPage:
        """Fetch public JD page text if allowed by robots.txt and not gated."""
        if not url or not self.is_allowed_by_robots(url):
            emails, exp_min, exp_max, keywords = extract_jd_metadata(fallback_text)
            return FetchedJobPage(
                url=url,
                jd_text=fallback_text,
                emails_found=emails,
                keywords=keywords,
                exp_min=exp_min,
                exp_max=exp_max,
                blocked=bool(url),
                block_reason="Disallowed by robots.txt or invalid URL" if url else "",
            )

        try:
            with httpx.Client(timeout=self._timeout, follow_redirects=True) as client:
                resp = client.get(url, headers={"User-Agent": USER_AGENT})
            if resp.status_code in {401, 403, 429}:
                emails, exp_min, exp_max, keywords = extract_jd_metadata(fallback_text)
                return FetchedJobPage(
                    url=url,
                    jd_text=fallback_text,
                    emails_found=emails,
                    keywords=keywords,
                    exp_min=exp_min,
                    exp_max=exp_max,
                    blocked=True,
                    block_reason=f"HTTP {resp.status_code}",
                )
            html = resp.text
            lowered = html.lower()
            if any(marker in lowered for marker in _CAPTCHA_MARKERS) and len(html) < 20000:
                emails, exp_min, exp_max, keywords = extract_jd_metadata(fallback_text)
                return FetchedJobPage(
                    url=url,
                    jd_text=fallback_text,
                    emails_found=emails,
                    keywords=keywords,
                    exp_min=exp_min,
                    exp_max=exp_max,
                    blocked=True,
                    block_reason="Anti-bot or CAPTCHA gate encountered",
                )
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            text = "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())
            if len(text) < len(fallback_text):
                text = fallback_text
            emails, exp_min, exp_max, keywords = extract_jd_metadata(text)
            return FetchedJobPage(
                url=url,
                jd_text=text,
                emails_found=emails,
                keywords=keywords,
                exp_min=exp_min,
                exp_max=exp_max,
            )
        except Exception as exc:
            logger.warning("Fetch failed for %s: %s", url, exc)
            emails, exp_min, exp_max, keywords = extract_jd_metadata(fallback_text)
            return FetchedJobPage(
                url=url,
                jd_text=fallback_text,
                emails_found=emails,
                keywords=keywords,
                exp_min=exp_min,
                exp_max=exp_max,
                blocked=True,
                block_reason=str(exc),
            )
