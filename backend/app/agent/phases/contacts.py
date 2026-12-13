"""Phase 4: Public HR/recruiter contact discovery and Application row creation."""

from __future__ import annotations

from sqlalchemy import select

from app.agent.phases import RunContext
from app.models import Application, ApplicationStatus, Company, Contact, PortalApplyStatus
from app.services.contact_discovery import (
    build_public_contact_search,
    discover_contact_for_job,
    upsert_contact,
)


def run_contacts(ctx: RunContext) -> list[tuple[Application, Contact | None]]:
    """Discover contact emails for shortlisted jobs and create Application records."""
    created: list[tuple[Application, Contact | None]] = []
    web_search_fn = build_public_contact_search(
        ctx.settings.search_provider,
        ctx.settings.search_api_key.get_secret_value(),
        ctx.settings.google_cse_cx,
    )

    for job, _score in ctx.shortlisted:
        existing_app = ctx.db.execute(
            select(Application).where(Application.job_id == job.id).limit(1)
        ).scalar_one_or_none()
        if existing_app is not None:
            contact = (
                ctx.db.get(Contact, existing_app.contact_id) if existing_app.contact_id else None
            )
            created.append((existing_app, contact))
            continue

        company = ctx.db.get(Company, job.company_id)
        assert company is not None

        discovered = discover_contact_for_job(
            jd_text=job.jd_text,
            job_url=job.url,
            company=company,
            fetch_company_site=(
                ctx.settings.app_env != "test" and bool(company.website or company.domain)
            ),
            web_search_fn=web_search_fn,
            enable_whois=ctx.settings.app_env != "test",
        )
        contact: Contact | None = None
        if discovered is not None:
            contact = upsert_contact(ctx.db, company.id, discovered)

        portal_only = (
            contact is None
            or "portal" in job.apply_method.lower()
            or "easy apply" in job.apply_method.lower()
        )
        portal_status = PortalApplyStatus.MANUAL_NEEDED if portal_only else PortalApplyStatus.NOT_NEEDED

        app = Application(
            job_id=job.id,
            contact_id=contact.id if contact else None,
            status=ApplicationStatus.DRAFTED,
            portal_apply=portal_status,
            email_source=discovered.source_type if discovered else None,
            source_email_url=discovered.source_url if discovered else None,
            email_confidence=discovered.confidence if discovered else None,
            remarks=(
                "Needs_Manual_Email (Portal apply needed)"
                if contact is None
                else ("Portal apply needed" if portal_status == PortalApplyStatus.MANUAL_NEEDED else "")
            ),
        )
        ctx.db.add(app)
        ctx.db.flush()

        if portal_status == PortalApplyStatus.MANUAL_NEEDED:
            ctx.manual_apply_jobs.append(
                {"company": company.name, "title": job.title, "url": job.url}
            )
        created.append((app, contact))

    ctx.db.commit()
    ctx.log_event("PHASE_4", f"Prepared {len(created)} application records")
    return created
