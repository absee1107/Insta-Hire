"""Tests for resume upload, parsing, Facts Ledger persistence, and anti-fabrication check."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.services.facts_ledger import validate_claims_against_ledger
from app.services.resume_parser import parse_resume_to_ledger


SAMPLE_RESUME = """Aarav Sharma
aarav.sharma@example.in | +91 98765 43210 | https://linkedin.com/in/aarav-sharma

Summary
10+ years of experience leading Generative AI and data platforms across GCP, Azure, and Databricks.

Skills
Generative AI, LLM, RAG, Databricks, SAS, SQL, Power BI, Alteryx, Python

Experience
Lead Data Architect | TechCorp India | Bengaluru | Jan 2022 - Present
- Leading 2 projects across Azure OpenAI and Databricks Delta Lake reducing latency by 35%.
- Built Power BI and SQL executive telemetry for 500 users.

Projects
Enterprise RAG Copilot: 6 member team delivering 40% faster retrieval on Vertex AI and Databricks.
Data Modernization: Migrated SAS workflows to SQL and Alteryx.

Certifications
Databricks Certified Data Engineer Professional

Education
B.Tech Computer Science
"""


def test_parse_and_validate_facts_ledger() -> None:
    """Parser extracts facts truthfully and validator rejects unverified claims."""
    ledger = parse_resume_to_ledger(SAMPLE_RESUME)
    assert ledger["identity"]["email"] == "aarav.sharma@example.in"
    assert "Databricks" in ledger["tools"]
    assert "GCP" in ledger["cloud"] or "Vertex AI" in ledger["cloud"]
    assert len(ledger["experience"]) >= 1

    ok, errors = validate_claims_against_ledger(
        "Led 2 projects on Databricks and Azure OpenAI improving latency by 35%.",
        ledger,
    )
    assert ok is True
    assert errors == []

    bad_ok, bad_errors = validate_claims_against_ledger(
        "Deployed Kubernetes clusters on AWS achieving 99% savings.",
        ledger,
    )
    assert bad_ok is False
    assert any("Kubernetes" in e for e in bad_errors)
    assert any("99%" in e for e in bad_errors)


def test_resume_upload_and_ledger_endpoints(test_settings: Settings) -> None:
    """Uploading a resume stores Master copy, Facts_Ledger.json, and DB rows."""
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "test-secret-api-key"}

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
        )
        assert resp.status_code == 201
        payload = resp.json()
        assert payload["is_active"] is True
        assert Path(payload["file_path"]).exists()

        ledger_resp = client.get(f"/api/v1/resumes/{payload['id']}/ledger", headers=headers)
        assert ledger_resp.status_code == 200
        assert "Databricks" in ledger_resp.json()["ledger"]["tools"]

        master_json = test_settings.applications_dir / "Master" / "Facts_Ledger.json"
        assert master_json.exists()

        bad_resp = client.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("malware.exe", b"nope", "application/octet-stream")},
        )
        assert bad_resp.status_code == 400
