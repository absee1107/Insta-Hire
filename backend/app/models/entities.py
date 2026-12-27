"""SQLAlchemy 2.x ORM entities matching Section 10.3 schema."""

from __future__ import annotations

from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, TimestampMixin
from app.models.enums import (
    ApplicationStatus,
    ChangedBy,
    ConfidenceLevel,
    DocumentKind,
    EmailDirection,
    EmailKind,
    EmailStatus,
    JobStatus,
    PortalApplyStatus,
    ScoreDecision,
)
from app.utils.time_ist import utc_now_iso


def _enum_col(enum_cls: type[Any]) -> Enum:
    return Enum(enum_cls, native_enum=False, length=32)


class CandidateProfile(TimestampMixin, Base):
    __tablename__ = "candidate_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    total_exp_years: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    notice_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    expected_ctc: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    target_roles_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    excluded_companies_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    user_id: Mapped[str] = mapped_column(String(120), nullable=False, default="default-user", index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    permissions_json: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: ["profile:read", "profile:edit_own"],
    )


class Resume(TimestampMixin, Base):
    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    uploaded_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    parsed_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    ledgers: Mapped[list[FactsLedger]] = relationship(back_populates="resume")


class FactsLedger(TimestampMixin, Base):
    __tablename__ = "facts_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    ledger_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    resume: Mapped[Resume] = relationship(back_populates="ledgers")


class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("name", "domain", name="uq_companies_name_domain"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    website: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    industry: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    contacts: Mapped[list[Contact]] = relationship(back_populates="company")
    jobs: Mapped[list[Job]] = relationship(back_populates="company")


class Contact(TimestampMixin, Base):
    __tablename__ = "contacts"
    __table_args__ = (UniqueConstraint("email", name="uq_contacts_email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    source_type: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    confidence: Mapped[ConfidenceLevel] = mapped_column(
        _enum_col(ConfidenceLevel),
        nullable=False,
        default=ConfidenceLevel.NONE,
    )
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_contacted_at: Mapped[str | None] = mapped_column(String(64), nullable=True)

    company: Mapped[Company] = relationship(back_populates="contacts")
    applications: Mapped[list[Application]] = relationship(back_populates="contact")


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source_portal", "source_job_id", name="uq_jobs_portal_job_id"),
        UniqueConstraint("jd_hash", name="uq_jobs_jd_hash"),
        Index("ix_jobs_dedupe_key", "dedupe_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_portal: Mapped[str] = mapped_column(String(120), nullable=False)
    source_job_id: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), nullable=False, index=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    work_mode: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    exp_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exp_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_text: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    posted_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    apply_method: Mapped[str] = mapped_column(String(64), nullable=False, default="external")
    jd_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    jd_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    keywords_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        _enum_col(JobStatus),
        nullable=False,
        default=JobStatus.NEW,
        index=True,
    )
    ats_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    resume_variant: Mapped[str | None] = mapped_column(String(8), nullable=True)
    offer_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    benchmark_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    outcome_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome_detail: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    company: Mapped[Company] = relationship(back_populates="jobs")
    scores: Mapped[list[JobScore]] = relationship(back_populates="job")
    application: Mapped[Application | None] = relationship(back_populates="job", uselist=False)


class JobScore(TimestampMixin, Base):
    __tablename__ = "job_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    skills: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seniority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    domain: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    penalties_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    matched_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    gaps_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    decision: Mapped[ScoreDecision] = mapped_column(
        _enum_col(ScoreDecision),
        nullable=False,
        default=ScoreDecision.SKIP,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")

    job: Mapped[Job] = relationship(back_populates="scores")


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("job_id", name="uq_applications_job_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        _enum_col(ApplicationStatus),
        nullable=False,
        default=ApplicationStatus.DRAFTED,
        index=True,
    )
    portal_apply: Mapped[PortalApplyStatus] = mapped_column(
        _enum_col(PortalApplyStatus),
        nullable=False,
        default=PortalApplyStatus.NOT_NEEDED,
    )
    email_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_email_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    email_confidence: Mapped[ConfidenceLevel | None] = mapped_column(
        _enum_col(ConfidenceLevel),
        nullable=True,
    )
    follow_up_due: Mapped[str | None] = mapped_column(String(64), nullable=True)
    folder_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    remarks: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tailoring_diff_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    interview_prep_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    needs_manual_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    negotiation_flag: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    negotiation_prep_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    job: Mapped[Job] = relationship(back_populates="application")
    contact: Mapped[Contact | None] = relationship(back_populates="applications")
    documents: Mapped[list[Document]] = relationship(back_populates="application")
    emails: Mapped[list[Email]] = relationship(back_populates="application")
    response_logs: Mapped[list[ResponseLog]] = relationship(back_populates="application")


class Document(TimestampMixin, Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[DocumentKind] = mapped_column(_enum_col(DocumentKind), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    application: Mapped[Application] = relationship(back_populates="documents")


class Email(TimestampMixin, Base):
    __tablename__ = "emails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    direction: Mapped[EmailDirection] = mapped_column(_enum_col(EmailDirection), nullable=False)
    kind: Mapped[EmailKind] = mapped_column(_enum_col(EmailKind), nullable=False)
    to_addr: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    cc: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attachments_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[EmailStatus] = mapped_column(
        _enum_col(EmailStatus),
        nullable=False,
        default=EmailStatus.DRAFT,
        index=True,
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    gate_results_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    sent_at: Mapped[str | None] = mapped_column(String(64), nullable=True)

    application: Mapped[Application] = relationship(back_populates="emails")


class ResponseLog(TimestampMixin, Base):
    __tablename__ = "response_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    from_addr: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    old_status: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    new_status: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    next_action: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    next_action_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="JobPilot")
    occurred_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)

    application: Mapped[Application] = relationship(back_populates="response_logs")


class ChangeLog(TimestampMixin, Base):
    __tablename__ = "change_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_table: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    field: Mapped[str] = mapped_column(String(120), nullable=False)
    old_value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    new_value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    changed_by: Mapped[ChangedBy] = mapped_column(
        _enum_col(ChangedBy),
        nullable=False,
        default=ChangedBy.JOBPILOT,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    changed_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class Run(TimestampMixin, Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    finished_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING")
    counts_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    errors_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    report_md: Mapped[str] = mapped_column(Text, nullable=False, default="")

    events: Mapped[list[RunEvent]] = relationship(back_populates="run")
    skill_gaps: Mapped[list[SkillGap]] = relationship(back_populates="run")


class RunEvent(TimestampMixin, Base):
    __tablename__ = "run_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    level: Mapped[str] = mapped_column(String(32), nullable=False, default="INFO")
    phase: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)

    run: Mapped[Run] = relationship(back_populates="events")


class RunLock(TimestampMixin, Base):
    __tablename__ = "run_locks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    acquired_at: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SkillGap(TimestampMixin, Base):
    __tablename__ = "skill_gaps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    skill: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    frequency: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    example_job_ids_json: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)

    run: Mapped[Run] = relationship(back_populates="skill_gaps")


class Setting(TimestampMixin, Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSON, nullable=False)


class SearchLog(TimestampMixin, Base):
    __tablename__ = "search_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    keyword: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    results_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OK")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    searched_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class CompanyBrief(TimestampMixin, Base):
    __tablename__ = "company_briefs"

    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brief_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    fetched_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class AtsReport(TimestampMixin, Base):
    __tablename__ = "ats_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    variant: Mapped[str] = mapped_column(String(8), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    keyword_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    format_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    section_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quantification_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    gaps_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    evaluated_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class SalaryBenchmark(TimestampMixin, Base):
    __tablename__ = "salary_benchmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    p25: Mapped[float | None] = mapped_column(Float, nullable=True)
    p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    p75: Mapped[float | None] = mapped_column(Float, nullable=True)
    p90: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(32), nullable=False, default="INR LPA")
    source: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Insufficient_Data")
    fetched_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class Critique(TimestampMixin, Base):
    __tablename__ = "critiques"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    artifact: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0")
    failures_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    loop_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evaluated_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class WeeklyInsight(TimestampMixin, Base):
    __tablename__ = "weekly_insights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_at: Mapped[str | None] = mapped_column(String(64), nullable=True)


class StoryBank(TimestampMixin, Base):
    __tablename__ = "story_bank"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    star_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    embedding_json: Mapped[list[float]] = mapped_column(JSON, nullable=False, default=list)
    strength_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source_bullet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class StoryVariant(TimestampMixin, Base):
    __tablename__ = "story_variants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    story_id: Mapped[int] = mapped_column(
        ForeignKey("story_bank.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    variant_label: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    uses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class InterviewSession(TimestampMixin, Base):
    __tablename__ = "interview_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="IN_PROGRESS")
    state_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    turns_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    total_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    delivery_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    audio_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    debrief_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class DeliveryMetric(TimestampMixin, Base):
    __tablename__ = "delivery_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    turn: Mapped[int] = mapped_column(Integer, nullable=False)
    wpm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    filler_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    long_pauses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    combined_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    coaching_tips_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class StudyPack(TimestampMixin, Base):
    __tablename__ = "study_packs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    docx_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    resources_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Started")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class Flashcard(TimestampMixin, Base):
    __tablename__ = "flashcards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    front: Mapped[str] = mapped_column(Text, nullable=False)
    back: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ease: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    next_review: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso, index=True)
    reps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class CompanyPlaybook(TimestampMixin, Base):
    __tablename__ = "company_playbooks"

    company: Mapped[str] = mapped_column(String(255), primary_key=True)
    playbook_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    sources_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    docx_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class TopicScore(TimestampMixin, Base):
    __tablename__ = "topic_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    window: Mapped[str] = mapped_column(String(32), nullable=False, default="30d")
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class DailyBriefing(TimestampMixin, Base):
    __tablename__ = "daily_briefings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    brief_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    brief_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class CurriculumWeek(TimestampMixin, Base):
    __tablename__ = "curriculum_roadmap"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_no: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    theme: Mapped[str] = mapped_column(String(255), nullable=False)
    study_pack_id: Mapped[int | None] = mapped_column(
        ForeignKey("study_packs.id", ondelete="SET NULL"),
        nullable=True,
    )
    project: Mapped[str] = mapped_column(Text, nullable=False, default="")
    quiz_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    cert_suggestion: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Pending")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class FreelanceBid(TimestampMixin, Base):
    """Freelance project bid draft & status tracker (Upwork/Freelancer/Fiverr/Truelancer/Toptal)."""

    __tablename__ = "freelance_bids"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True, default="upwork")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    client_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    budget_text: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    skills_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    scope_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    proposal_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    proposed_rate: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    estimated_timeline: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFTED", index=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class SuppressedAddress(TimestampMixin, Base):
    """Suppression list of bounced/complained/unsubscribed recipient addresses (Task 27)."""

    __tablename__ = "suppression_list"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    reason: Mapped[str] = mapped_column(String(120), nullable=False, default="bounce")
    source: Mapped[str] = mapped_column(String(120), nullable=False, default="system")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class EmailAccount(TimestampMixin, Base):
    """Connected email account state for Gmail OAuth2 and Local Outlook MAPI (Task 32)."""

    __tablename__ = "email_accounts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    avatar_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Disconnected")
    scopes: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    last_verified: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class TrainingContent(TimestampMixin, Base):
    """Generated Teacher Mode syllabus and practice DOCX packs (Task 33)."""

    __tablename__ = "training_content"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    skill_level: Mapped[str] = mapped_column(String(64), nullable=False, default="intermediate")
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    syllabus_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    practice_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    resources_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class UploadedPractice(TimestampMixin, Base):
    """Uploaded code/notes/documents for Task 33 AI Trainer review."""

    __tablename__ = "uploaded_practice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    topic: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    uploaded_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class PracticeReview(TimestampMixin, Base):
    """Code review or JD-based document review results & DOCX artifact (Task 33)."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    upload_id: Mapped[int] = mapped_column(
        ForeignKey("uploaded_practice.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    review_type: Mapped[str] = mapped_column(String(64), nullable=False, default="code_review")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="REVIEWED")
    findings_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    docx_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class SkillGraphNode(TimestampMixin, Base):
    """Task 34 F1: Dependency graph of skills and prerequisites."""

    __tablename__ = "skills_graph"

    skill: Mapped[str] = mapped_column(String(120), primary_key=True)
    prereqs: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="core")


class LearnerState(TimestampMixin, Base):
    """Task 34 F1: Per-user mastery score (0-100) for each skill."""

    __tablename__ = "learner_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True, default="default-user")
    skill: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    mastery: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_tested: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PracticeLab(TimestampMixin, Base):
    """Task 34 F2: Generated runnable hands-on coding/SQL/DAX lab."""

    __tablename__ = "labs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="python")
    task_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    starter_code: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tests_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    rubric_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class LabAttempt(TimestampMixin, Base):
    """Task 34 F2: Submitted lab output/code and auto-grader feedback."""

    __tablename__ = "lab_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lab_id: Mapped[int] = mapped_column(
        ForeignKey("labs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    submitted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="GRADED")
    feedback_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class WrittenAnswer(TimestampMixin, Base):
    """Task 34 F8: Long-form written answer graded against interview rubric."""

    __tablename__ = "written_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    interviewer_mode: Mapped[str] = mapped_column(String(64), nullable=False, default="Strict Technical")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="GRADED")
    feedback_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)


class SocraticSession(TimestampMixin, Base):
    """Task 34 F6: Question-first Socratic tutor conversation (max 5 turns)."""

    __tablename__ = "socratic_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="Socratic")
    turns_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ts: Mapped[str] = mapped_column(String(64), nullable=False, default=utc_now_iso)
