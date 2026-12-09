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
    follow_up_due: Mapped[str | None] = mapped_column(String(64), nullable=True)
    folder_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    remarks: Mapped[str] = mapped_column(Text, nullable=False, default="")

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
