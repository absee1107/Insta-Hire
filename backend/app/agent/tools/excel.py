"""Excel tracker export generated exclusively from SQLite (Phase 9)."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Application,
    ChangeLog,
    Company,
    Contact,
    Document,
    DocumentKind,
    Email,
    EmailDirection,
    Job,
    JobScore,
    ResponseLog,
    Run,
    ScoreDecision,
    SkillGap,
)
from app.utils.time_ist import format_ist, utc_now

logger = logging.getLogger(__name__)

_HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)

_STATUS_FILLS: dict[str, PatternFill] = {
    "Drafted": PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid"),
    "Applied": PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid"),
    "Responded": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
    "Interview": PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
    "Offer": PatternFill(start_color="BBF7D0", end_color="BBF7D0", fill_type="solid"),
    "Rejected": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
    "Closed": PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid"),
}


def _fmt_ist_safe(ts: str | None) -> str:
    if not ts:
        return ""
    try:
        return format_ist(ts)
    except Exception:
        return ts


def _style_sheet(ws: Worksheet, headers: list[str]) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def _finalize_sheet_widths(ws: Worksheet) -> None:
    if ws.max_row >= 1 and ws.max_column >= 1:
        ws.auto_filter.ref = ws.dimensions
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col), default=12)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 46)


def _display_app_status(status_val: str) -> str:
    return status_val.capitalize()


def _display_email_status(email: Email | None) -> str:
    if email is None:
        return "Not created"
    mapping = {
        "DRAFT": "Draft created",
        "SENT": "Sent",
        "BOUNCED": "Bounced",
        "FAILED": "Draft created",
    }
    return mapping.get(email.status.value, email.status.value)


def _display_portal_apply(val: str) -> str:
    mapping = {
        "NOT_NEEDED": "Not needed",
        "MANUAL_NEEDED": "Manual needed",
        "DONE": "Done",
    }
    return mapping.get(val, val)


def build_tracker_workbook(db: Session) -> Workbook:
    """Build the 6-sheet Tracker.xlsx workbook strictly from SQLite tables."""
    wb = Workbook()
    # Remove default sheet after creating named sheets
    ws_apps = wb.active
    ws_apps.title = "Applications"
    ws_resp = wb.create_sheet("Response_Log")
    ws_chg = wb.create_sheet("Change_Log")
    ws_rej = wb.create_sheet("Rejected_Jobs")
    ws_runs = wb.create_sheet("Run_Summary")
    ws_gaps = wb.create_sheet("Skill_Gaps")

    # 1. Applications
    app_headers = [
        "Sr No", "Date Found", "Job ID", "Company", "Job Title / Profile", "Location",
        "Work Mode", "Experience Req", "Salary Shown", "Source Portal", "Job URL",
        "Fit Score", "Matched Skills", "Gaps", "Recruiter Name", "Recruiter Email",
        "Email Source", "Email Confidence", "Resume Path", "Cover Letter Path",
        "Cover Sheet Path", "JD Path", "Email Path", "Email Status", "Email Sent At",
        "Portal Apply", "Application Status", "Last Updated", "Follow-up Due",
        "Folder Path", "Remarks",
    ]
    _style_sheet(ws_apps, app_headers)

    app_rows = db.execute(
        select(Application, Job, Company)
        .join(Job, Application.job_id == Job.id)
        .join(Company, Job.company_id == Company.id)
        .order_by(Application.id.asc())
    ).all()

    for idx, (app, job, company) in enumerate(app_rows, start=1):
        contact = db.get(Contact, app.contact_id) if app.contact_id else None
        score = db.execute(
            select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
        ).scalar_one_or_none()
        docs = db.execute(select(Document).where(Document.application_id == app.id)).scalars().all()
        doc_by_kind = {d.kind: d.file_path for d in docs}
        email = db.execute(
            select(Email)
            .where(Email.application_id == app.id, Email.direction == EmailDirection.OUT)
            .order_by(Email.id.desc())
            .limit(1)
        ).scalar_one_or_none()

        exp_req = ""
        if job.exp_min is not None and job.exp_max is not None:
            exp_req = f"{job.exp_min}-{job.exp_max} yrs"
        elif job.exp_min is not None:
            exp_req = f"{job.exp_min}+ yrs"

        app_status_label = _display_app_status(app.status.value)
        ws_apps.append([
            idx,
            _fmt_ist_safe(job.created_at),
            job.source_job_id,
            company.name,
            job.title,
            job.location,
            job.work_mode,
            exp_req,
            job.salary_text,
            job.source_portal,
            job.url,
            score.total if score else "",
            ", ".join(score.matched_json) if score else "",
            ", ".join(score.gaps_json) if score else "",
            contact.name if contact else "",
            contact.email if contact else "",
            contact.source_type if contact else "",
            contact.confidence.value if contact else "NONE",
            doc_by_kind.get(DocumentKind.RESUME_PDF, doc_by_kind.get(DocumentKind.RESUME_DOCX, "")),
            doc_by_kind.get(DocumentKind.COVER_PDF, doc_by_kind.get(DocumentKind.COVER_DOCX, "")),
            doc_by_kind.get(DocumentKind.COVER_SHEET, ""),
            doc_by_kind.get(DocumentKind.JD, ""),
            doc_by_kind.get(DocumentKind.EMAIL_EML, ""),
            _display_email_status(email),
            _fmt_ist_safe(email.sent_at) if email else "",
            _display_portal_apply(app.portal_apply.value),
            app_status_label,
            _fmt_ist_safe(app.updated_at),
            _fmt_ist_safe(app.follow_up_due),
            app.folder_path,
            app.remarks,
        ])
        row_num = ws_apps.max_row
        # Hyperlinks for Job URL (col 11) and Folder Path (col 30)
        if job.url.startswith(("http://", "https://")):
            url_cell = ws_apps.cell(row=row_num, column=11)
            url_cell.hyperlink = job.url
            url_cell.font = Font(color="1D4ED8", underline="single")
        if app.folder_path:
            folder_cell = ws_apps.cell(row=row_num, column=30)
            folder_cell.hyperlink = Path(app.folder_path).resolve().as_uri()
            folder_cell.font = Font(color="1D4ED8", underline="single")
        # Conditional color for Application Status (col 27)
        status_cell = ws_apps.cell(row=row_num, column=27)
        if app_status_label in _STATUS_FILLS:
            status_cell.fill = _STATUS_FILLS[app_status_label]

    # Data validation on status columns
    if ws_apps.max_row >= 2:
        dv_app = DataValidation(
            type="list",
            formula1='"Shortlisted,Drafted,Applied,Responded,Interview,Rejected,Offer,Closed"',
            allow_blank=True,
        )
        ws_apps.add_data_validation(dv_app)
        dv_app.add(f"AA2:AA{max(ws_apps.max_row, 100)}")

        dv_email = DataValidation(
            type="list",
            formula1='"Not created,Draft created,Sent,Bounced"',
            allow_blank=True,
        )
        ws_apps.add_data_validation(dv_email)
        dv_email.add(f"X2:X{max(ws_apps.max_row, 100)}")

    # 2. Response_Log
    _style_sheet(
        ws_resp,
        [
            "Timestamp", "Job ID", "Company", "Event", "From", "Summary",
            "Old Status", "New Status", "Next Action", "Next Action Date", "Source",
        ],
    )
    resp_rows = db.execute(select(ResponseLog).order_by(ResponseLog.id.asc())).scalars().all()
    for r in resp_rows:
        app = db.get(Application, r.application_id)
        job = db.get(Job, app.job_id) if app else None
        comp = db.get(Company, job.company_id) if job else None
        ws_resp.append([
            _fmt_ist_safe(r.occurred_at),
            job.source_job_id if job else "",
            comp.name if comp else "",
            r.event_type,
            r.from_addr,
            r.summary,
            r.old_status,
            r.new_status,
            r.next_action,
            _fmt_ist_safe(r.next_action_date),
            r.source,
        ])

    # 3. Change_Log
    _style_sheet(
        ws_chg,
        ["Timestamp", "Job ID", "Field changed", "Old value", "New value", "Changed by", "Reason"],
    )
    chg_rows = db.execute(select(ChangeLog).order_by(ChangeLog.id.asc())).scalars().all()
    for c in chg_rows:
        job_ref = str(c.entity_id)
        if c.entity_table == "applications":
            app = db.get(Application, c.entity_id)
            if app:
                job = db.get(Job, app.job_id)
                if job:
                    job_ref = job.source_job_id
        elif c.entity_table == "jobs":
            job = db.get(Job, c.entity_id)
            if job:
                job_ref = job.source_job_id
        ws_chg.append([
            _fmt_ist_safe(c.changed_at),
            job_ref,
            f"{c.entity_table}.{c.field}",
            c.old_value,
            c.new_value,
            c.changed_by.value,
            c.reason,
        ])

    # 4. Rejected_Jobs
    _style_sheet(ws_rej, ["Date", "Job ID", "Company", "Title", "URL", "Fit Score", "Reason"])
    rej_rows = db.execute(
        select(JobScore, Job, Company)
        .join(Job, JobScore.job_id == Job.id)
        .join(Company, Job.company_id == Company.id)
        .where(JobScore.decision == ScoreDecision.SKIP)
        .order_by(JobScore.id.desc())
    ).all()
    for sc, job, comp in rej_rows:
        ws_rej.append([
            _fmt_ist_safe(sc.created_at),
            job.source_job_id,
            comp.name,
            job.title,
            job.url,
            sc.total,
            sc.reason,
        ])

    # 5. Run_Summary
    _style_sheet(
        ws_runs,
        [
            "Date", "Found", "Shortlisted", "Applied-docs ready", "Drafts",
            "Sent", "Skipped", "Replies processed", "Errors", "Run duration",
        ],
    )
    for run in db.execute(select(Run).order_by(Run.id.desc())).scalars().all():
        counts = run.counts_json or {}
        duration_str = ""
        if run.started_at and run.finished_at:
            try:
                dt_start = datetime.fromisoformat(run.started_at)
                dt_end = datetime.fromisoformat(run.finished_at)
                duration_str = f"{int((dt_end - dt_start).total_seconds())}s"
            except ValueError:
                duration_str = ""
        ws_runs.append([
            _fmt_ist_safe(run.started_at),
            counts.get("found", 0),
            counts.get("shortlisted", 0),
            counts.get("docs_ready", 0),
            counts.get("drafts", 0),
            counts.get("sent", 0),
            counts.get("skipped", 0),
            counts.get("replies_processed", 0),
            len(run.errors_json or []),
            duration_str,
        ])

    # 6. Skill_Gaps
    _style_sheet(ws_gaps, ["Date", "Skill", "Frequency across JDs", "Example Job IDs"])
    for gap in db.execute(select(SkillGap).order_by(SkillGap.frequency.desc())).scalars().all():
        ws_gaps.append([
            _fmt_ist_safe(gap.created_at),
            gap.skill,
            gap.frequency,
            ", ".join(str(jid) for jid in gap.example_job_ids_json),
        ])

    for sheet in (ws_apps, ws_resp, ws_chg, ws_rej, ws_runs, ws_gaps):
        _finalize_sheet_widths(sheet)

    return wb


def export_tracker_xlsx(db: Session, data_dir: Path) -> Path:
    """Regenerate DATA_DIR/Applications/Tracker.xlsx with backup fallback on write error."""
    apps_dir = data_dir / "Applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    target = apps_dir / "Tracker.xlsx"
    wb = build_tracker_workbook(db)
    try:
        wb.save(str(target))
        return target
    except Exception as exc:
        logger.warning("Primary Tracker.xlsx save failed (%s); writing backup file.", exc)
        date_str = format_ist(utc_now(), "%Y-%m-%d")
        backup = apps_dir / f"Tracker_Backup_{date_str}.xlsx"
        wb.save(str(backup))
        return backup
