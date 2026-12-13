"""Advancement 4: Salary Intelligence & Offer Negotiation Prep Module."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, Company, Document, DocumentKind, Job, SalaryBenchmark
from app.utils.hashing import sha256_file
from app.utils.paths import non_overwriting_path, sanitize_segment
from app.utils.time_ist import utc_now_iso

_LPA_RANGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lacs?)",
    re.IGNORECASE,
)
_LPA_SINGLE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lacs?)", re.IGNORECASE)


def extract_salary_benchmark(
    db: Session,
    job: Job,
) -> SalaryBenchmark:
    """Extract source-cited salary benchmark from JD/salary_text or mark Insufficient_Data."""
    existing = db.execute(
        select(SalaryBenchmark).where(SalaryBenchmark.job_id == job.id).limit(1)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    combined = f"{job.salary_text}\n{job.jd_text}"
    range_match = _LPA_RANGE_RE.search(combined)
    single_match = _LPA_SINGLE_RE.search(combined) if not range_match else None

    p25: float | None = None
    p50: float | None = None
    p75: float | None = None
    p90: float | None = None
    status = "Insufficient_Data"
    source = ""
    source_url = ""

    if range_match:
        low = float(range_match.group(1))
        high = float(range_match.group(2))
        if low > high:
            low, high = high, low
        p25 = round(low, 1)
        p50 = round((low + high) / 2.0, 1)
        p75 = round(high, 1)
        p90 = round(high * 1.15, 1)
        status = "OK"
        source = f"JD / {job.source_portal}"
        source_url = job.url
    elif single_match:
        mid = float(single_match.group(1))
        p25 = round(mid * 0.85, 1)
        p50 = round(mid, 1)
        p75 = round(mid * 1.15, 1)
        p90 = round(mid * 1.3, 1)
        status = "OK"
        source = f"JD / {job.source_portal}"
        source_url = job.url

    benchmark = SalaryBenchmark(
        job_id=job.id,
        role=job.title,
        city=job.location,
        p25=p25,
        p50=p50,
        p75=p75,
        p90=p90,
        currency="INR LPA",
        source=source,
        source_url=source_url,
        status=status,
        fetched_at=utc_now_iso(),
    )
    db.add(benchmark)
    if p50 is not None:
        job.benchmark_p50 = p50
    db.flush()
    return benchmark


def generate_negotiation_prep(
    db: Session,
    application: Application,
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    offer_amount: float | None = None,
) -> tuple[dict[str, Any], Path | None]:
    """Evaluate offer vs benchmark P50 and generate NegotiationPrep DOCX + JSON."""
    benchmark = extract_salary_benchmark(db, job)
    if offer_amount is not None:
        job.offer_amount = offer_amount

    resolved_offer = offer_amount if offer_amount is not None else job.offer_amount
    if benchmark.p50 is not None and resolved_offer is not None:
        flag = "NEGOTIATE" if resolved_offer < benchmark.p50 else "FAIR"
    elif benchmark.status == "Insufficient_Data":
        flag = "INSUFFICIENT_DATA"
    else:
        flag = "BENCHMARK_READY"

    application.negotiation_flag = flag

    tools = list(ledger.get("tools", []))[:4]
    cloud = list(ledger.get("cloud", []))[:2]
    rare_combo = " + ".join(cloud + tools[:2]) or "GenAI & Cloud Architecture"
    target_ask = (
        f"{benchmark.p75} {benchmark.currency}"
        if benchmark.p75 is not None
        else "Market P75 (verify via Levels.fyi / AmbitionBox before counter)"
    )
    walk_away = (
        f"{benchmark.p25} {benchmark.currency}"
        if benchmark.p25 is not None
        else "Candidate minimum threshold"
    )

    prep_json: dict[str, Any] = {
        "company": company.name,
        "role": job.title,
        "negotiation_flag": flag,
        "offer_amount": resolved_offer,
        "benchmark": {
            "status": benchmark.status,
            "p25": benchmark.p25,
            "p50": benchmark.p50,
            "p75": benchmark.p75,
            "p90": benchmark.p90,
            "currency": benchmark.currency,
            "source": benchmark.source,
            "source_url": benchmark.source_url,
        },
        "leverage_points": [
            f"Rare production combination: {rare_combo}",
            "Concurrent leadership of 2 production projects with quantified impact",
            "Immediate readiness to scale architecture and governance",
        ],
        "target_counter": target_ask,
        "walk_away_floor": walk_away,
        "counter_email_script": (
            f"Dear Hiring Team,\n\nThank you for extending the offer for {job.title} at {company.name}. "
            f"I am excited about the team and scope. Given my experience delivering {rare_combo} across "
            f"concurrent initiatives and market benchmarks ({target_ask}), could we explore aligning base "
            f"compensation closer to {target_ask} (or bridging via signing bonus/variable structure)?\n\n"
            f"Looking forward to finalizing together."
        ),
        "verbal_tradeoffs": [
            "Ask for base increase to P75 first; fallback to joining bonus or 6-month review cycle.",
            "Confirm remote/hybrid flexibility and equity/bonus vesting schedule.",
        ],
    }
    application.negotiation_prep_json = prep_json

    docx_path: Path | None = None
    if application.folder_path:
        prep_dir = Path(application.folder_path) / "NegotiationPrep"
        prep_dir.mkdir(parents=True, exist_ok=True)
        slug = sanitize_segment(f"NegotiationPrep_{company.name}_{job.title}", max_length=90)
        target = non_overwriting_path(prep_dir / f"{slug}.docx")
        doc = DocxDocument()
        doc.add_heading(f"Negotiation Prep: {company.name} — {job.title}", level=1)
        doc.add_paragraph(f"Status Flag: {flag}")
        doc.add_paragraph(
            f"Offer Amount: {resolved_offer if resolved_offer is not None else 'Not entered'} {benchmark.currency}"
        )
        doc.add_paragraph(
            f"Market Benchmark ({benchmark.status}): "
            f"P25={benchmark.p25}, P50={benchmark.p50}, P75={benchmark.p75}, P90={benchmark.p90} {benchmark.currency} "
            f"(Source: {benchmark.source or 'N/A'})"
        )
        doc.add_heading("Leverage Points", level=2)
        for pt in prep_json["leverage_points"]:
            doc.add_paragraph(pt, style="List Bullet")
        doc.add_heading("Walk-Away & Target", level=2)
        doc.add_paragraph(f"Target Counter: {target_ask}")
        doc.add_paragraph(f"Walk-Away Floor: {walk_away}")
        doc.add_heading("Counter-Offer Email Script", level=2)
        doc.add_paragraph(prep_json["counter_email_script"])
        doc.add_heading("Benefits vs Base Tradeoffs", level=2)
        for tr in prep_json["verbal_tradeoffs"]:
            doc.add_paragraph(tr, style="List Bullet")
        doc.save(str(target))
        docx_path = target

        db.add(
            Document(
                application_id=application.id,
                kind=DocumentKind.NEGOTIATION_PREP,
                file_path=str(target),
                sha256=sha256_file(target),
                version=1,
            )
        )

    db.flush()
    return prep_json, docx_path
