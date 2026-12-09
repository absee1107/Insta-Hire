"""Phase 2: Search Indian job portals, filter, dedupe, and rank up to MAX_JOBS_PER_RUN."""

from __future__ import annotations

from app.agent.phases import RunContext
from app.agent.tools.fetch import extract_jd_metadata
from app.agent.tools.search import JobSearchHit, build_query_matrix
from app.models import JobStatus
from app.services.job_ingestion import filter_hit_reason, ingest_job_hit


def run_search(ctx: RunContext) -> None:
    """Execute Phase 2 query matrix with 3-day fallback, filter, and dedupe."""
    target_roles = ctx.profile.target_roles_json if ctx.profile else []
    excluded = ctx.profile.excluded_companies_json if ctx.profile else []
    queries = build_query_matrix(target_roles=target_roles)

    raw_hits: list[JobSearchHit] = []
    for recency_days in (1, 3):
        raw_hits.clear()
        for q in queries:
            try:
                hits = ctx.search_provider.search_with_fallback(
                    query=q["query"],
                    simple_query=q["simple_query"],
                    location=q["location"],
                    recency_days=recency_days,
                )
                raw_hits.extend(hits)
            except Exception as exc:
                ctx.errors.append(f"Search failed for {q['simple_query']}: {exc}")
        if len(raw_hits) >= 5 or recency_days == 3:
            if recency_days == 3 and len(raw_hits) < 5:
                ctx.assumptions.append("Fewer than 5 hits in 24h; expanded search window to 3 days.")
            break

    # Deduplicate hits inside this batch by URL or company+title+location before DB ingest
    seen_keys: set[str] = set()
    unique_hits: list[JobSearchHit] = []
    for hit in raw_hits:
        key = f"{hit.company.strip().lower()}|{hit.title.strip().lower()}|{hit.location.strip().lower()}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_hits.append(hit)

    ctx.counts["found"] += len(unique_hits)

    for hit in unique_hits:
        if len(ctx.candidate_jobs) >= ctx.settings.max_jobs_per_run:
            break
        skip_reason = filter_hit_reason(hit, excluded_companies=excluded)
        if skip_reason:
            ctx.counts["skipped"] += 1
            ctx.log_event("PHASE_2", f"Filtered out {hit.company} - {hit.title}: {skip_reason}")
            continue

        _, exp_min, exp_max, keywords = extract_jd_metadata(hit.jd_text or hit.snippet)
        job = ingest_job_hit(
            db=ctx.db,
            hit=hit,
            jd_text=hit.jd_text or hit.snippet,
            keywords=keywords,
            exp_min=exp_min,
            exp_max=exp_max,
            status=JobStatus.NEW,
        )
        if job is not None:
            ctx.candidate_jobs.append(job)

    ctx.db.commit()
    ctx.log_event(
        "PHASE_2",
        f"Captured {len(ctx.candidate_jobs)} new jobs (total found={ctx.counts['found']})",
    )
