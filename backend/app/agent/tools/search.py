"""SearchProvider interface, universal Data/Analytics/GenAI query matrix, public/RSS adapters, and audit."""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.agent.tools.fetch import sanitize_html_text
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

DATA_ANALYTICS_TOOLS = [
    "SQL",
    "Power BI",
    "Tableau",
    "Alteryx",
    "SAS",
    "Excel",
    "Python",
    "Databricks",
    "Snowflake",
    "BigQuery",
    "Looker",
]

DATA_ANALYTICS_CONTEXT_KEYWORDS = [
    "Reporting",
    "Dashboards",
    "KPIs",
    "ETL",
    "Data Warehousing",
    "Data Governance",
    "Visualization",
    "GenAI in Analytics",
]

DEFAULT_QUERY_PAIRS: list[tuple[str, list[str]]] = [
    ("GenAI architect", ["Azure OpenAI", "Vertex AI", "Databricks", "RAG", "LLM"]),
    ("Lead data scientist", ["GCP", "Azure", "Databricks", "GenAI"]),
    ("Databricks architect", ["Azure", "GCP", "Delta Lake", "MLflow"]),
    ("Data Analytics Manager", ["SQL", "Power BI", "Tableau", "Alteryx", "SAS"]),
    ("Senior Data Analyst", ["SQL", "Power BI", "Python", "Snowflake", "Reporting"]),
    ("Reporting Analyst", ["Power BI", "SQL", "Excel", "Dashboards", "KPIs"]),
    ("Business Intelligence Developer", ["Power BI", "Tableau", "Looker", "ETL", "BigQuery"]),
    ("Data & Reporting Lead", ["Power BI", "Alteryx", "SQL", "Data Governance", "GenAI"]),
    ("Analytics Consultant", ["SAS", "Databricks", "SQL", "Visualization"]),
    ("Data Strategy Manager", ["Data Warehousing", "GenAI", "Snowflake", "Azure"]),
]

PORTAL_DISCOVERY_SOURCES = [
    "LinkedIn Jobs",
    "Naukri",
    "Indeed",
    "Monster/Foundit",
    "JobsAhead",
    "TimesJobs",
    "Shine",
    "Hirist",
    "Instahyre",
    "CutShort",
    "iimjobs",
    "Glassdoor",
    "Wellfound",
    "Google Jobs",
    "Analytics Vidhya Jobs",
    "RemoteOK",
    "WeWorkRemotely",
    "Remotive",
    "Arbeitnow",
    "Jobicy",
    "Himalayas",
    "HN Who's Hiring",
    "Upwork",
    "Freelancer.com",
    "Toptal",
    "Fiverr",
    "Truelancer",
    "Company Career Pages",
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


@dataclass
class SearchAttemptResult:
    """Auditable outcome of a single search query against a provider."""

    source: str
    keyword: str
    hits: list[JobSearchHit]
    status: str  # OK | EMPTY | BLOCKED | ERROR
    url: str = ""
    error_message: str = ""


def build_query_matrix(
    target_roles: list[str] | None = None,
    locations: list[str] | None = None,
    search_profiles: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Build multi-profile India + Remote query matrix across profiles, tools, and cities."""
    locs = [loc.strip() for loc in (locations or INDIA_LOCATIONS[:5]) if str(loc).strip()] or INDIA_LOCATIONS[:5]
    queries: list[dict[str, str]] = []
    seen_roles: set[str] = set()

    if search_profiles:
        for idx, prof in enumerate(search_profiles):
            if not prof.get("enabled", True):
                continue
            role = str(prof.get("name", "")).strip()
            if not role:
                continue
            seen_roles.add(role.lower())
            city = locs[idx % len(locs)]
            skills = [str(k).strip() for k in (prof.get("keywords") or []) if str(k).strip()][:5]
            skill_expr = " OR ".join(f'"{s}"' if " " in s else s for s in (skills or ["SQL", "Power BI", "GenAI"]))
            queries.append(
                {
                    "query": f'"{role}" ({skill_expr}) {city} India',
                    "simple_query": f"{role} {city} India",
                    "location": city,
                    "profile": role,
                }
            )

    if target_roles:
        for idx, role in enumerate(target_roles[:10]):
            clean_role = role.strip()
            if not clean_role or clean_role.lower() in seen_roles:
                continue
            seen_roles.add(clean_role.lower())
            city = locs[(idx + len(queries)) % len(locs)]
            queries.append(
                {
                    "query": f'"{clean_role}" (SQL OR "Power BI" OR Tableau OR Alteryx OR Databricks OR GenAI) {city} India',
                    "simple_query": f"{clean_role} {city} India",
                    "location": city,
                    "profile": clean_role,
                }
            )

    if queries:
        return queries

    for idx, (role, skills) in enumerate(DEFAULT_QUERY_PAIRS):
        city = locs[idx % len(locs)]
        skill_expr = " OR ".join(f'"{s}"' if " " in s else s for s in skills)
        queries.append(
            {
                "query": f'"{role}" ({skill_expr}) {city} India',
                "simple_query": f"{role} {city} India",
                "location": city,
                "profile": role,
            }
        )
    return queries


class SearchProvider(ABC):
    """Abstract interface for compliant job search providers."""

    source_name: str = "unknown"
    endpoint_url: str = ""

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
        return self.search_audited(
            query=query,
            simple_query=simple_query,
            location=location,
            recency_days=recency_days,
        ).hits

    def search_audited(
        self,
        query: str,
        simple_query: str,
        location: str = "India",
        recency_days: int = 1,
    ) -> SearchAttemptResult:
        """Execute search with fallback and return structured audit metadata for search_log."""
        try:
            hits = self.search(query=query, location=location, recency_days=recency_days)
            return SearchAttemptResult(
                source=self.source_name,
                keyword=query,
                hits=hits,
                status="OK" if hits else "EMPTY",
                url=self.endpoint_url,
            )
        except Exception as primary_exc:
            logger.warning("Primary search failed (%s); retrying simplified query.", primary_exc)
            try:
                hits = self.search(query=simple_query, location=location, recency_days=recency_days)
                return SearchAttemptResult(
                    source=self.source_name,
                    keyword=simple_query,
                    hits=hits,
                    status="OK" if hits else "EMPTY",
                    url=self.endpoint_url,
                    error_message=f"Primary failed ({primary_exc}); simplified succeeded",
                )
            except httpx.HTTPStatusError as http_exc:
                code = http_exc.response.status_code
                status = "BLOCKED" if code in {401, 403, 429} else "ERROR"
                return SearchAttemptResult(
                    source=self.source_name,
                    keyword=simple_query,
                    hits=[],
                    status=status,
                    url=self.endpoint_url,
                    error_message=f"HTTP {code}: {http_exc}",
                )
            except Exception as fallback_exc:
                return SearchAttemptResult(
                    source=self.source_name,
                    keyword=simple_query,
                    hits=[],
                    status="ERROR",
                    url=self.endpoint_url,
                    error_message=str(fallback_exc),
                )

    def search_multi_source_audited(
        self,
        query: str,
        simple_query: str,
        location: str = "India",
        recency_days: int = 1,
        sources_enabled: list[str] | None = None,
    ) -> list[SearchAttemptResult]:
        """Default multi-source hook returns the single audited search result."""
        return [
            self.search_audited(
                query=query,
                simple_query=simple_query,
                location=location,
                recency_days=recency_days,
            )
        ]


class FixtureSearchProvider(SearchProvider):
    """In-memory / fixture search provider used for offline dry runs and tests."""

    source_name = "fixture"
    endpoint_url = "memory://fixtures"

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


class BuiltinPublicSearchProvider(SearchProvider):
    """Compliant multi-portal public feed search (Remotive, RemoteOK, Arbeitnow, Jobicy, Indeed RSS)."""

    source_name = "universal_public"
    endpoint_url = "https://remotive.com/api/remote-jobs"

    def __init__(self, timeout: float = 10.0) -> None:
        self._timeout = timeout
        self._cache: dict[str, list[JobSearchHit]] = {}
        self._blocked_sources: dict[str, tuple[str, str]] = {}

    def _query_tokens(self, query: str) -> list[str]:
        return [
            t.strip('()"').lower()
            for t in query.split()
            if len(t.strip('()"')) > 2 and t.upper() not in {"AND", "OR", "INDIA"}
        ]

    def _matches_tokens(self, hit: JobSearchHit, tokens: list[str]) -> bool:
        if not tokens:
            return True
        haystack = f"{hit.title} {hit.company} {hit.jd_text} {hit.snippet}".lower()
        return any(tok in haystack for tok in tokens)

    def _fetch_remotive(self) -> list[JobSearchHit]:
        if "remotive" in self._cache:
            return self._cache["remotive"]
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get("https://remotive.com/api/remote-jobs", params={"category": "data"})
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        for item in data.get("jobs", []):
            cand_loc = str(item.get("candidate_required_location", ""))
            loc_low = cand_loc.lower()
            if not any(k in loc_low for k in ("india", "anywhere", "worldwide", "apac")):
                continue
            desc = sanitize_html_text(str(item.get("description", "")))
            hits.append(
                JobSearchHit(
                    title=str(item.get("title", "")),
                    company=str(item.get("company_name", "")),
                    location="Remote India" if "india" not in loc_low else cand_loc,
                    work_mode="Remote India",
                    source_portal="remotive_public",
                    source_job_id=f"remotive-{item.get('id', '')}",
                    url=str(item.get("url", "")),
                    posted_at=str(item.get("publication_date", "")),
                    salary_text=str(item.get("salary", "")),
                    snippet=desc[:300],
                    jd_text=desc,
                )
            )
        self._cache["remotive"] = hits
        return hits

    def _fetch_remoteok(self) -> list[JobSearchHit]:
        if "remoteok" in self._cache:
            return self._cache["remoteok"]
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            resp = client.get("https://remoteok.com/api", params={"tag": "data"})
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        if isinstance(data, list):
            for item in data[1:]:
                if not isinstance(item, dict) or not item.get("position"):
                    continue
                loc = str(item.get("location", ""))
                loc_low = loc.lower()
                if loc and not any(k in loc_low for k in ("india", "worldwide", "anywhere", "remote", "apac")):
                    continue
                desc = sanitize_html_text(str(item.get("description", "")))
                hits.append(
                    JobSearchHit(
                        title=str(item.get("position", "")),
                        company=str(item.get("company", "")),
                        location="Remote India" if "india" not in loc_low else loc,
                        work_mode="Remote India",
                        source_portal="remoteok_data",
                        source_job_id=f"remoteok-{item.get('id', '')}",
                        url=str(item.get("url", "")),
                        posted_at=str(item.get("date", "")),
                        snippet=desc[:300],
                        jd_text=desc,
                    )
                )
        self._cache["remoteok"] = hits
        return hits

    def _fetch_arbeitnow(self) -> list[JobSearchHit]:
        if "arbeitnow" in self._cache:
            return self._cache["arbeitnow"]
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get("https://www.arbeitnow.com/api/job-board-api")
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        for item in data.get("data", []):
            loc = str(item.get("location", ""))
            loc_low = loc.lower()
            title = str(item.get("title", ""))
            desc = sanitize_html_text(str(item.get("description", "")))
            haystack_loc = f"{loc_low} {title.lower()}"
            if not any(k in haystack_loc for k in ("india", "worldwide", "anywhere", "apac")):
                continue
            hits.append(
                JobSearchHit(
                    title=title,
                    company=str(item.get("company_name", "")),
                    location="Remote India" if "india" not in loc_low else loc,
                    work_mode="Remote India" if bool(item.get("remote")) else "Hybrid",
                    source_portal="arbeitnow_public",
                    source_job_id=f"arb-{item.get('slug', '')}",
                    url=str(item.get("url", "")),
                    posted_at=str(item.get("created_at", "")),
                    snippet=desc[:300],
                    jd_text=desc,
                )
            )
        self._cache["arbeitnow"] = hits
        return hits

    def _fetch_jobicy(self) -> list[JobSearchHit]:
        if "jobicy" in self._cache:
            return self._cache["jobicy"]
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get(
                "https://jobicy.com/api/v2/remote-jobs",
                params={"count": 30, "industry": "data-science"},
            )
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        for item in data.get("jobs", []):
            geo = str(item.get("jobGeo", ""))
            if geo and not any(k in geo.lower() for k in ("india", "anywhere", "apac", "worldwide")):
                continue
            desc = sanitize_html_text(str(item.get("jobDescription", "") or item.get("jobExcerpt", "")))
            hits.append(
                JobSearchHit(
                    title=str(item.get("jobTitle", "")),
                    company=str(item.get("companyName", "")),
                    location="Remote India" if "india" not in geo.lower() else geo,
                    work_mode="Remote India",
                    source_portal="jobicy_data",
                    source_job_id=f"jobicy-{item.get('id', '')}",
                    url=str(item.get("url", "")),
                    posted_at=str(item.get("pubDate", "")),
                    snippet=desc[:300],
                    jd_text=desc,
                )
            )
        self._cache["jobicy"] = hits
        return hits

    def _fetch_indeed_rss(self, query: str, location: str) -> list[JobSearchHit]:
        url = "https://in.indeed.com/rss"
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            resp = client.get(url, params={"q": query, "l": location})
            resp.raise_for_status()
            xml_text = resp.text
        root = ET.fromstring(xml_text)
        hits: list[JobSearchHit] = []
        for item in root.findall(".//item")[:15]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = sanitize_html_text((item.findtext("description") or "").strip())
            pub_date = (item.findtext("pubDate") or "").strip()
            parts = [p.strip() for p in title.split(" - ")]
            role = parts[0] if parts else title
            company = parts[1] if len(parts) > 1 else "Unknown"
            hits.append(
                JobSearchHit(
                    title=role,
                    company=company,
                    location=location,
                    work_mode="Hybrid",
                    source_portal="indeed_rss",
                    source_job_id=sha256_text(link or title)[:16],
                    url=link,
                    posted_at=pub_date,
                    snippet=desc[:300],
                    jd_text=desc,
                )
            )
        return hits

    def _fetch_weworkremotely(self) -> list[JobSearchHit]:
        if "weworkremotely" in self._cache:
            return self._cache["weworkremotely"]
        url = "https://weworkremotely.com/remote-jobs.rss"
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            resp = client.get(url)
            resp.raise_for_status()
            xml_text = resp.text
        root = ET.fromstring(xml_text)
        hits: list[JobSearchHit] = []
        for item in root.findall(".//item")[:25]:
            title_raw = (item.findtext("title") or "").strip()
            region = (item.findtext("region") or "").strip()
            if region and not any(k in region.lower() for k in ("anywhere", "worldwide", "india", "apac", "global")):
                continue
            parts = [p.strip() for p in title_raw.split(":", 1)]
            company = parts[0] if len(parts) > 1 else "Remote Co"
            role = parts[1] if len(parts) > 1 else title_raw
            desc = sanitize_html_text((item.findtext("description") or "").strip())
            link = (item.findtext("link") or "").strip()
            hits.append(
                JobSearchHit(
                    title=role,
                    company=company,
                    location=region or "Global Remote",
                    work_mode="Remote",
                    source_portal="weworkremotely_rss",
                    source_job_id=f"wwr-{sha256_text(link or title_raw)[:14]}",
                    url=link,
                    posted_at=(item.findtext("pubDate") or "").strip(),
                    snippet=desc[:300],
                    jd_text=desc,
                )
            )
        self._cache["weworkremotely"] = hits
        return hits

    def _fetch_himalayas(self) -> list[JobSearchHit]:
        if "himalayas" in self._cache:
            return self._cache["himalayas"]
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            resp = client.get("https://himalayas.app/jobs/api", params={"limit": 30})
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        for item in data.get("jobs", []):
            locs = [str(x) for x in (item.get("locationRestrictions") or [])]
            loc_str = ", ".join(locs) if locs else "Global Remote"
            desc = sanitize_html_text(str(item.get("description", "") or item.get("excerpt", "")))
            hits.append(
                JobSearchHit(
                    title=str(item.get("title", "")),
                    company=str(item.get("companyName", "")),
                    location=loc_str,
                    work_mode="Remote",
                    source_portal="himalayas_public",
                    source_job_id=f"him-{sha256_text(str(item.get('guid', item.get('title', ''))))[:14]}",
                    url=str(item.get("applicationLink", "") or item.get("guid", "")),
                    posted_at=str(item.get("pubDate", "")),
                    snippet=desc[:300],
                    jd_text=desc,
                )
            )
        self._cache["himalayas"] = hits
        return hits

    def _fetch_hn_hiring(self) -> list[JobSearchHit]:
        if "hn_hiring" in self._cache:
            return self._cache["hn_hiring"]
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            resp = client.get(
                "https://hn.algolia.com/api/v1/search_by_date",
                params={"tags": "job", "hitsPerPage": 25},
            )
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        for item in data.get("hits", []):
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            text = sanitize_html_text(str(item.get("story_text", "") or title))
            company = title.split(" is hiring", 1)[0].split(" (", 1)[0][:80] or "YC Startup"
            hits.append(
                JobSearchHit(
                    title=title[:180],
                    company=company,
                    location="Global Remote" if "remote" in f"{title} {text}".lower() else "",
                    work_mode="Remote" if "remote" in f"{title} {text}".lower() else "Hybrid",
                    source_portal="hn_hiring_public",
                    source_job_id=f"hn-{item.get('objectID', '')}",
                    url=str(item.get("url", "") or f"https://news.ycombinator.com/item?id={item.get('objectID', '')}"),
                    posted_at=str(item.get("created_at", "")),
                    snippet=text[:300],
                    jd_text=text,
                )
            )
        self._cache["hn_hiring"] = hits
        return hits

    def _fetch_company_careers(self) -> list[JobSearchHit]:
        """Query public Greenhouse JSON career boards for Data/AI/Analytics firms (India/Remote)."""
        if "company_careers" in self._cache:
            return self._cache["company_careers"]
        boards = [("databricks", "Databricks"), ("gitlab", "GitLab")]
        hits: list[JobSearchHit] = []
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            for slug, company_name in boards:
                try:
                    resp = client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
                    if resp.status_code != 200:
                        continue
                    for job in (resp.json().get("jobs") or [])[:40]:
                        loc_name = str((job.get("location") or {}).get("name", ""))
                        title = str(job.get("title", ""))
                        if not any(k in loc_name.lower() for k in ("india", "bengaluru", "bangalore", "remote", "anywhere")):
                            continue
                        hits.append(
                            JobSearchHit(
                                title=title,
                                company=company_name,
                                location=loc_name or "Remote",
                                work_mode="Remote" if "remote" in loc_name.lower() else "Hybrid",
                                source_portal="company_careers",
                                source_job_id=f"gh-{slug}-{job.get('id', '')}",
                                url=str(job.get("absolute_url", "")),
                                posted_at=str(job.get("updated_at", "")),
                                snippet=f"{company_name} careers opening: {title} ({loc_name})",
                                jd_text=f"{title} at {company_name} in {loc_name}",
                            )
                        )
                except Exception:
                    continue
        self._cache["company_careers"] = hits
        return hits

    def _fetch_freelance_feeds(self) -> list[JobSearchHit]:
        """Fetch public freelance Data/GenAI/BI project opportunities from Freelancer.com open API."""
        if "freelance_feeds" in self._cache:
            return self._cache["freelance_feeds"]
        with httpx.Client(timeout=self._timeout, headers={"User-Agent": "JobPilot/1.0"}) as client:
            resp = client.get(
                "https://www.freelancer.com/api/projects/0.1/projects/active/",
                params={"query": "Power BI GenAI Python Data Analytics", "limit": 15, "compact": "true"},
            )
            resp.raise_for_status()
            data = resp.json()
        hits: list[JobSearchHit] = []
        projects = ((data.get("result") or {}).get("projects") or []) if isinstance(data, dict) else []
        for proj in projects:
            title = str(proj.get("title", "")).strip()
            if not title:
                continue
            desc = sanitize_html_text(str(proj.get("preview_description", "") or title))
            budget = proj.get("budget") or {}
            curr = ((proj.get("currency") or {}).get("code") or "USD")
            budget_txt = f"{curr} {budget.get('minimum', '')}-{budget.get('maximum', '')}".strip(" -")
            seo_url = str(proj.get("seo_url", "")).lstrip("/")
            url = f"https://www.freelancer.com/projects/{seo_url}" if seo_url else "https://www.freelancer.com"
            hits.append(
                JobSearchHit(
                    title=title,
                    company="Freelancer Client",
                    location="Global Remote",
                    work_mode="Remote",
                    source_portal="freelance_feeds",
                    source_job_id=f"fl-{proj.get('id', '')}",
                    url=url,
                    salary_text=budget_txt,
                    apply_method="freelance_bid",
                    snippet=desc[:300],
                    jd_text=desc,
                    extra={"is_freelance": True, "platform": "freelancer", "budget_text": budget_txt},
                )
            )
        self._cache["freelance_feeds"] = hits
        return hits

    def search_multi_source_audited(
        self,
        query: str,
        simple_query: str,
        location: str = "India",
        recency_days: int = 1,
        sources_enabled: list[str] | None = None,
    ) -> list[SearchAttemptResult]:
        """Poll all enabled public JSON/RSS sources with isolated audit status per source."""
        tokens = self._query_tokens(query)
        attempts: list[SearchAttemptResult] = []
        enabled_set = {s.strip() for s in sources_enabled} if sources_enabled is not None else None
        fetchers = [
            ("remotive_public", "https://remotive.com/api/remote-jobs", self._fetch_remotive),
            ("remoteok_data", "https://remoteok.com/api?tag=data", self._fetch_remoteok),
            ("arbeitnow_public", "https://www.arbeitnow.com/api/job-board-api", self._fetch_arbeitnow),
            ("jobicy_data", "https://jobicy.com/api/v2/remote-jobs", self._fetch_jobicy),
            ("indeed_rss", "https://in.indeed.com/rss", lambda: self._fetch_indeed_rss(simple_query, location)),
            ("weworkremotely_rss", "https://weworkremotely.com/remote-jobs.rss", self._fetch_weworkremotely),
            ("himalayas_public", "https://himalayas.app/jobs/api", self._fetch_himalayas),
            ("hn_hiring_public", "https://hn.algolia.com/api/v1/search_by_date?tags=job", self._fetch_hn_hiring),
            ("company_careers", "https://boards-api.greenhouse.io/v1/boards", self._fetch_company_careers),
            ("freelance_feeds", "https://www.freelancer.com/api/projects/0.1/projects/active/", self._fetch_freelance_feeds),
        ]
        for source_name, endpoint, fn in fetchers:
            if enabled_set is not None and source_name not in enabled_set:
                continue
            if source_name in self._blocked_sources:
                st, _ = self._blocked_sources[source_name]
                attempts.append(
                    SearchAttemptResult(
                        source=source_name,
                        keyword=simple_query,
                        hits=[],
                        status=st,
                        url=endpoint,
                        error_message="",
                    )
                )
                continue
            try:
                raw = fn()
                filtered = [h for h in raw if self._matches_tokens(h, tokens)][:12]
                attempts.append(
                    SearchAttemptResult(
                        source=source_name,
                        keyword=simple_query,
                        hits=filtered,
                        status="OK" if filtered else "EMPTY",
                        url=endpoint,
                    )
                )
            except httpx.HTTPStatusError as http_exc:
                code = http_exc.response.status_code
                status = "BLOCKED" if code in {401, 403, 429} else "ERROR"
                err_msg = f"HTTP {code}: {http_exc}"
                if status == "BLOCKED":
                    self._blocked_sources[source_name] = (status, err_msg)
                attempts.append(
                    SearchAttemptResult(
                        source=source_name,
                        keyword=simple_query,
                        hits=[],
                        status=status,
                        url=endpoint,
                        error_message=err_msg,
                    )
                )
            except Exception as exc:
                attempts.append(
                    SearchAttemptResult(
                        source=source_name,
                        keyword=simple_query,
                        hits=[],
                        status="ERROR",
                        url=endpoint,
                        error_message=str(exc),
                    )
                )
        return attempts

    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        all_hits: list[JobSearchHit] = []
        for attempt in self.search_multi_source_audited(query, query, location, recency_days):
            all_hits.extend(attempt.hits)
        return all_hits[:25]


class SerpApiSearchProvider(SearchProvider):
    """Google Jobs search via SerpAPI when configured with SEARCH_API_KEY."""

    source_name = "serpapi_google_jobs"
    endpoint_url = "https://serpapi.com/search.json"

    def __init__(self, api_key: str, timeout: float = 15.0) -> None:
        self._api_key = api_key
        self._timeout = timeout

    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        chips = "date_posted:today" if recency_days <= 1 else ("date_posted:3days" if recency_days <= 3 else "date_posted:week")
        params = {
            "engine": "google_jobs",
            "q": query,
            "location": f"{location}, India" if "india" not in location.lower() else location,
            "chips": chips,
            "api_key": self._api_key,
        }
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get(self.endpoint_url, params=params)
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
                    work_mode="Remote"
                    if item.get("detected_extensions", {}).get("work_from_home")
                    else "Hybrid",
                    snippet=item.get("description", "")[:300],
                    jd_text=item.get("description", ""),
                )
            )
        return hits


class GoogleCseSearchProvider(SearchProvider):
    """Google Custom Search JSON API provider for major boards & company career pages."""

    source_name = "google_cse"
    endpoint_url = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, api_key: str, cx: str = "", timeout: float = 15.0) -> None:
        self._api_key = api_key
        self._cx = cx
        self._timeout = timeout

    def search(self, query: str, location: str = "India", recency_days: int = 1) -> list[JobSearchHit]:
        if not self._cx:
            raise ValueError("Google CSE CX identifier is not configured.")
        params = {
            "key": self._api_key,
            "cx": self._cx,
            "q": query,
            "dateRestrict": f"d{max(1, recency_days)}",
        }
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get(self.endpoint_url, params=params)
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


def build_search_provider(provider_name: str, api_key: str, cx: str = "") -> SearchProvider:
    """Factory selecting the configured SearchProvider with multi-portal public fallback."""
    name = provider_name.strip().lower()
    if name == "serpapi" and api_key.strip():
        return SerpApiSearchProvider(api_key=api_key.strip())
    if name == "google_cse" and api_key.strip() and cx.strip():
        return GoogleCseSearchProvider(api_key=api_key.strip(), cx=cx.strip())
    if name == "fixture":
        return FixtureSearchProvider([])
    return BuiltinPublicSearchProvider()
