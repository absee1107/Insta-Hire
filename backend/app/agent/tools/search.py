"""SearchProvider interface, India job query matrix, and search adapters."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.utils.hashing import sha256_text

logger = logging.getLogger(__name__)

INDIA_LOCATIONS = [
    "Bengaluru",
    "Hyderabad",
    "Pune",
    "Gurugram",
    "Noida",
    "Mumbai",
    "Chennai",
    "Kolkata",
    "Remote India",
]

DEFAULT_QUERY_PAIRS: list[tuple[str, list[str]]] = [
    ("GenAI architect", ["Azure OpenAI", "Vertex AI", "Databricks", "RAG", "LLM"]),
    ("Lead data scientist", ["GCP", "Azure", "Databricks", "GenAI"]),
    ("Databricks architect", ["Azure", "GCP", "Delta Lake", "MLflow"]),
    ("Analytics manager", ["SAS", "SQL", "Power BI", "Alteryx"]),
    ("BI lead", ["Power BI", "Azure", "Databricks"]),
    ("AI/ML engineering manager", ["GenAI", "GCP", "Azure"]),
]


@dataclass
class JobSearchHit:
    """Normalized job search result returned by any SearchProvider."""

    title: str
    company: str
    location: str
    source_portal: str
    url: str
    source_job_id: str = ""
    work_mode: str = "Hybrid"
    exp_min: int | None = None
    exp_max: int | None = None
    salary_text: str = ""
    posted_at: str | None = None
    apply_method: str = "external"
    snippet: str = ""
    jd_text: str = ""
    company_website: str = ""
    company_domain: str = ""
    industry: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def resolved_job_id(self) -> str:
        """Return portal ID or deterministic hash of company+title+location."""
        if self.source_job_id.strip():
            return self.source_job_id.strip()
        return sha256_text(f"{self.company}|{self.title}|{self.location}")[:16]


def build_query_matrix(
    target_roles: list[str] | None = None,
    locations: list[str] | None = None,
) -> list[dict[str, str]]:
    """Build India-focused query matrix across target roles, core skills, and cities."""
    locs = locations or INDIA_LOCATIONS[:4]
    queries: list[dict[str, str]] = []
    if target_roles:
        for idx, role in enumerate(target_roles[:6]):
            city = locs[idx % len(locs)]
            queries.append(
                {
                    "query": f'"{role}" (GenAI OR GCP OR Azure OR Databricks OR "Power BI") {city} India',
                    "simple_query": f"{role} {city} India",
                    "location": city,
                }
            )
        return queries

    for idx, (role, skills) in enumerate(DEFAULT_QUERY_PAIRS):
        city = locs[idx % len(locs)]
        skill_expr = " OR ".join(f'"{s}"' if " " in s else s for s in skills)
        queries.append(
            {
                "query": f'"{role}" ({skill_expr}) {city} India',
                "simple_query": f"{role} {city} India",
                "location": city,
            }
        )
    return queries


class SearchProvider(ABC):
    """Abstract interface for compliant job search providers."""

    @abstractmethod
    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        """Execute a search query and return normalized hits."""

    def search_with_fallback(
        self,
        query: str,
        simple_query: str,
        location: str = "India",
        recency_days: int = 1,
    ) -> list[JobSearchHit]:
        """Retry once with a simpler query on transient failure (Section 4 fallback)."""
        try:
            return self.search(query=query, location=location, recency_days=recency_days)
        except Exception as exc:
            logger.warning("Primary search failed (%s); retrying simplified query.", exc)
            return self.search(query=simple_query, location=location, recency_days=recency_days)


class FixtureSearchProvider(SearchProvider):
    """In-memory / fixture search provider used for offline dry runs and tests."""

    def __init__(self, hits: list[JobSearchHit] | None = None) -> None:
        self._hits = hits if hits is not None else []

    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        if not self._hits:
            return []
        q_tokens = [tok.strip('()"').lower() for tok in query.split() if len(tok.strip('()"')) > 2]
        matched: list[JobSearchHit] = []
        for hit in self._hits:
            haystack = f"{hit.title} {hit.company} {hit.location} {hit.jd_text}".lower()
            if not q_tokens or any(tok in haystack for tok in q_tokens):
                matched.append(hit)
        return matched


class SerpApiSearchProvider(SearchProvider):
    """Google Jobs search via SerpAPI when configured with SEARCH_API_KEY."""

    def __init__(self, api_key: str, timeout: float = 15.0) -> None:
        self._api_key = api_key
        self._timeout = timeout

    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        chips = "date_posted:today" if recency_days <= 1 else "date_posted:3days"
        params = {
            "engine": "google_jobs",
            "q": query,
            "location": f"{location}, India" if "india" not in location.lower() else location,
            "chips": chips,
            "api_key": self._api_key,
        }
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get("https://serpapi.com/search.json", params=params)
            resp.raise_for_status()
            data = resp.json()

        hits: list[JobSearchHit] = []
        for item in data.get("jobs_results", []):
            apply_opts = item.get("apply_options") or []
            url = apply_opts[0].get("link", "") if apply_opts else item.get("share_link", "")
            hits.append(
                JobSearchHit(
                    title=item.get("title", ""),
                    company=item.get("company_name", ""),
                    location=item.get("location", location),
                    source_portal="google_jobs",
                    source_job_id=str(item.get("job_id", "")),
                    url=url,
                    posted_at=item.get("detected_extensions", {}).get("posted_at"),
                    salary_text=item.get("detected_extensions", {}).get("salary", ""),
                    work_mode=item.get("detected_extensions", {}).get("work_from_home")
                    and "Remote"
                    or "Hybrid",
                    snippet=item.get("description", "")[:300],
                    jd_text=item.get("description", ""),
                )
            )
        return hits


class GoogleCseSearchProvider(SearchProvider):
    """Google Custom Search JSON API provider for public career pages."""

    def __init__(self, api_key: str, cx: str = "", timeout: float = 15.0) -> None:
        self._api_key = api_key
        self._cx = cx
        self._timeout = timeout

    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        if not self._cx:
            return []
        params = {
            "key": self._api_key,
            "cx": self._cx,
            "q": query,
            "dateRestrict": f"d{max(1, recency_days)}",
        }
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get("https://www.googleapis.com/customsearch/v1", params=params)
            resp.raise_for_status()
            data = resp.json()

        hits: list[JobSearchHit] = []
        for item in data.get("items", []):
            title_raw = item.get("title", "")
            parts = [p.strip() for p in title_raw.split(" - ")]
            hits.append(
                JobSearchHit(
                    title=parts[0] if parts else title_raw,
                    company=parts[1] if len(parts) > 1 else "Unknown",
                    location=location,
                    source_portal="google_cse",
                    url=item.get("link", ""),
                    snippet=item.get("snippet", ""),
                    jd_text=item.get("snippet", ""),
                )
            )
        return hits


def build_search_provider(provider_name: str, api_key: str) -> SearchProvider:
    """Factory selecting the configured SearchProvider with safe offline fallback."""
    name = provider_name.strip().lower()
    if name == "serpapi" and api_key.strip():
        return SerpApiSearchProvider(api_key=api_key.strip())
    if name == "google_cse" and api_key.strip():
        return GoogleCseSearchProvider(api_key=api_key.strip())
    return FixtureSearchProvider([])
