"""Resume text extraction and structured Facts Ledger parsing."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pypdf import PdfReader

ALLOWED_RESUME_EXTENSIONS = {".docx", ".pdf", ".txt", ".md"}
MAX_RESUME_BYTES = 10 * 1024 * 1024

KNOWN_CLOUD_PLATFORMS = [
    "Google Cloud Platform",
    "GCP",
    "Microsoft Azure",
    "Azure",
    "AWS",
    "Amazon Web Services",
    "Vertex AI",
    "Azure OpenAI",
    "BigQuery",
]

KNOWN_TOOLS = [
    "Databricks",
    "SAS",
    "SQL",
    "Power BI",
    "Alteryx",
    "Python",
    "PySpark",
    "Spark",
    "Delta Lake",
    "MLflow",
    "LangChain",
    "Docker",
    "FastAPI",
    "Git",
    "Snowflake",
    "Airflow",
    "dbt",
    "Tableau",
    "Kubernetes",
    "Terraform",
]

KNOWN_SKILLS = [
    "Generative AI",
    "GenAI",
    "LLM",
    "RAG",
    "Prompt Engineering",
    "Machine Learning",
    "Data Science",
    "Data Engineering",
    "Business Intelligence",
    "Solution Architecture",
    "Analytics",
    "MLOps",
    "NLP",
]

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}|\+\d{1,3}[\s-]?\d{6,14}")
_LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?", re.IGNORECASE)
_METRIC_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\b\d+(?:\.\d+)?x\b|\$\d+(?:\.\d+)?[MBK]?|\b\d+\+?\s*(?:years?|yrs?|projects?|engineers?|analysts?|users?|clients?|models?))",
    re.IGNORECASE,
)
_DATE_RANGE_RE = re.compile(
    r"([A-Za-z]{3,9}\s+\d{4}|\d{4})\s*[-–to]+\s*(Present|Current|[A-Za-z]{3,9}\s+\d{4}|\d{4})",
    re.IGNORECASE,
)


def extract_resume_text(file_path: Path) -> str:
    """Extract plain text from a DOCX, PDF, or text resume file."""
    suffix = file_path.suffix.lower()
    if suffix not in ALLOWED_RESUME_EXTENSIONS:
        raise ValueError(f"Unsupported resume file extension: {suffix}")

    if suffix in {".txt", ".md"}:
        return file_path.read_text(encoding="utf-8", errors="replace")

    if suffix == ".docx":
        doc = DocxDocument(str(file_path))
        lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    lines.append(" | ".join(cells))
        return "\n".join(lines)

    # .pdf
    reader = PdfReader(str(file_path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def _split_sections(raw_text: str) -> dict[str, list[str]]:
    """Split resume text into normalized section buckets by common headings."""
    heading_map = {
        "summary": "summary",
        "professional summary": "summary",
        "profile": "summary",
        "skills": "skills",
        "technical skills": "skills",
        "core competencies": "skills",
        "experience": "experience",
        "work experience": "experience",
        "professional experience": "experience",
        "employment": "experience",
        "projects": "projects",
        "key projects": "projects",
        "education": "education",
        "certifications": "certifications",
        "certificates": "certifications",
        "achievements": "achievements",
        "awards": "achievements",
        "publications": "publications",
    }
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        normalized = line.rstrip(":").lower()
        if normalized in heading_map:
            current = heading_map[normalized]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _extract_matching_terms(text: str, candidates: list[str]) -> list[str]:
    """Return candidate terms that appear as whole words/phrases in text."""
    found: list[str] = []
    lowered = text.lower()
    for term in candidates:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term.lower())}(?![A-Za-z0-9])")
        if pattern.search(lowered):
            found.append(term)
    return found


def _parse_experience_lines(lines: list[str]) -> list[dict[str, Any]]:
    """Parse experience lines into structured employer/title/date/bullet entries."""
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line in lines:
        is_bullet = line.startswith(("-", "•", "*"))
        clean_line = line.lstrip("-•* ").strip()
        date_match = _DATE_RANGE_RE.search(clean_line)

        if not is_bullet and (date_match or "|" in clean_line or " at " in clean_line.lower()):
            if current is not None:
                entries.append(current)
            start = date_match.group(1) if date_match else None
            end = date_match.group(2) if date_match else None
            header_text = _DATE_RANGE_RE.sub("", clean_line).strip(" |,-")
            parts = [p.strip() for p in re.split(r"\s*\|\s*|\s+at\s+|\s+—\s+", header_text) if p.strip()]
            title = parts[0] if parts else clean_line
            employer = parts[1] if len(parts) > 1 else None
            location = parts[2] if len(parts) > 2 else None
            current = {
                "employer": employer,
                "title": title,
                "start": start,
                "end": end,
                "location": location,
                "bullets": [],
                "metrics": [],
            }
        else:
            if current is None:
                current = {
                    "employer": None,
                    "title": None,
                    "start": None,
                    "end": None,
                    "location": None,
                    "bullets": [],
                    "metrics": [],
                }
            current["bullets"].append(clean_line)
            current["metrics"].extend(_METRIC_RE.findall(clean_line))

    if current is not None:
        entries.append(current)
    return entries


def _parse_projects(lines: list[str]) -> list[dict[str, Any]]:
    """Parse project lines into structured project entries without inventing fields."""
    projects: list[dict[str, Any]] = []
    for line in lines:
        clean = line.lstrip("-•* ").strip()
        if not clean:
            continue
        team_match = re.search(r"(\d+)\s*(?:member|engineer|person|people|team)", clean, re.I)
        tech = _extract_matching_terms(clean, KNOWN_TOOLS + KNOWN_CLOUD_PLATFORMS + KNOWN_SKILLS)
        parts = [p.strip() for p in clean.split(":", 1)]
        projects.append(
            {
                "name": parts[0],
                "role": None,
                "team_size": int(team_match.group(1)) if team_match else None,
                "outcome": parts[1] if len(parts) > 1 else clean,
                "tech": tech,
            }
        )
    return projects


def parse_resume_to_ledger(raw_text: str) -> dict[str, Any]:
    """Parse raw resume text into the canonical Phase 0.3 Facts Ledger schema."""
    sections = _split_sections(raw_text)
    header_lines = sections.get("header", [])
    full_name = header_lines[0] if header_lines else None
    if full_name and (_EMAIL_RE.search(full_name) or _PHONE_RE.search(full_name)):
        full_name = None

    email_match = _EMAIL_RE.search(raw_text)
    phone_match = _PHONE_RE.search(raw_text)
    linkedin_match = _LINKEDIN_RE.search(raw_text)
    exp_years_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?\s+of\s+experience", raw_text, re.I)

    summary_lines = sections.get("summary", [])
    summary = " ".join(summary_lines) if summary_lines else None

    cloud = _extract_matching_terms(raw_text, KNOWN_CLOUD_PLATFORMS)
    tools = _extract_matching_terms(raw_text, KNOWN_TOOLS)
    skill_names = _extract_matching_terms(raw_text, KNOWN_SKILLS)
    skills = [
        {
            "name": name,
            "level": None,
            "years": None,
            "evidence": f"Explicitly stated in resume text ({name})",
        }
        for name in skill_names
    ]

    experience = _parse_experience_lines(sections.get("experience", []))
    projects = _parse_projects(sections.get("projects", []))
    certifications = [ln.lstrip("-•* ").strip() for ln in sections.get("certifications", [])]
    education = [ln.lstrip("-•* ").strip() for ln in sections.get("education", [])]
    achievements = [ln.lstrip("-•* ").strip() for ln in sections.get("achievements", [])]
    publications = [ln.lstrip("-•* ").strip() for ln in sections.get("publications", [])]

    return {
        "identity": {
            "full_name": full_name,
            "email": email_match.group(0) if email_match else None,
            "phone": phone_match.group(0) if phone_match else None,
            "linkedin_url": linkedin_match.group(0) if linkedin_match else None,
            "total_exp_years": float(exp_years_match.group(1)) if exp_years_match else None,
        },
        "summary": summary,
        "skills": skills,
        "tools": tools,
        "cloud": cloud,
        "certifications": certifications,
        "experience": experience,
        "projects": projects,
        "education": education,
        "achievements": achievements,
        "publications": publications,
        "raw_text": raw_text,
    }
