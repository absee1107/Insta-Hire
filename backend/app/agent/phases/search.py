"""Phase 2: Search Indian job portals, record search_log audit rows, filter, and dedupe."""

from __future__ import annotations

from app.agent.phases import RunContext
from app.agent.tools.fetch import extract_jd_metadata
from app.agent.tools.search import JobSearchHit, build_query_matrix
from app.models import JobStatus, SearchLog
from app.services.freelance import create_or_get_freelance_bid, is_freelance_project
from app.services.job_ingestion import filter_hit_reason, ingest_job_hit, is_within_recency
from app.services.user_config import build_effective_target_roles, get_user_search_config
from app.utils.time_ist import utc_now_iso


def run_search(ctx: RunContext) -> None:
    """Execute Phase 2 multi-profile search, log search_log audit rows, filter geo/roles, and draft freelance bids."""
    user_cfg = get_user_search_config(ctx.db)
    target_roles = build_effective_target_roles(user_cfg, ctx.profile)
    excluded = ctx.profile.excluded_companies_json if ctx.profile else []
    queries = build_query_matrix(
        target_roles=target_roles,
        locations=user_cfg.locations,
        search_profiles=[p.model_dump() for p in user_cfg.search_profiles],
    )

    raw_hits: list[JobSearchHit] = []
    used_recency = 1
    for recency_days in (1, 3, 7):
        used_recency = recency_days
        raw_hits.clear()
        for q in queries:
            attempts = ctx.search_provider.search_multi_source_audited(
                query=q["query"],
                simple_query=q["simple_query"],
                location=q["location"],
                recency_days=recency_days,
                sources_enabled=user_cfg.sources_enabled,
            )
            for attempt in attempts:
                ctx.db.add(
                    SearchLog(
                        run_id=ctx.run.id,
                        source=attempt.source,
                        keyword=attempt.keyword,
                        results_count=len(attempt.hits),
                        status=attempt.status,
                        error_message=attempt.error_message,
                        url=attempt.url,
                        searched_at=utc_now_iso(),
                    )
                )
                if attempt.status in {"BLOCKED", "ERROR"} and attempt.error_message:
                    ctx.errors.append(f"Search [{attempt.source}] {attempt.status}: {attempt.error_message}")
                raw_hits.extend(h for h in attempt.hits if is_within_recency(h, recency_days))

        if len(raw_hits) >= 5 or recency_days == 7:
            if recency_days > 1:
                ctx.assumptions.append(
                    f"Expanded recency window to {used_recency} days for {ctx.search_provider.source_name}."
                )
            break

    # Deduplicate hits inside this batch by company+title+location before DB ingest
    seen_keys: set[str] = set()
    unique_hits: list[JobSearchHit] = []
    for hit in raw_hits:
        key = f"{hit.company.strip().lower()}|{hit.title.strip().lower()}|{hit.location.strip().lower()}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_hits.append(hit)

    ctx.counts["found"] += len(unique_hits)

    effective_max_jobs = min(ctx.settings.max_jobs_per_run, max(1, user_cfg.daily_limit))
    for hit in unique_hits:
        if len(ctx.candidate_jobs) >= effective_max_jobs:
            break
        skip_reason = filter_hit_reason(
            hit,
            excluded_companies=excluded,
            allow_global_remote=user_cfg.remote_only_global,
        )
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
            if is_freelance_project(hit.title, hit.jd_text, hit.source_portal, hit.url, hit.extra):
                create_or_get_freelance_bid(
                    db=ctx.db,
                    title=hit.title,
                    jd_text=hit.jd_text or hit.snippet,
                    platform=hit.source_portal,
                    client_name=hit.company,
                    url=hit.url,
                    budget_text=hit.salary_text or str(hit.extra.get("budget_text", "")),
                    job_id=job.id,
                    ledger=ctx.ledger,
                    profile=ctx.profile,
                    gemini=ctx.gemini,
                )

    ctx.db.commit()
    ctx.log_event(
        "PHASE_2",
        f"Source={ctx.search_provider.source_name}: raw_hits={len(raw_hits)}, ingested={len(ctx.candidate_jobs)}",
    )
