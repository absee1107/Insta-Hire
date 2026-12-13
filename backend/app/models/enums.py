"""Domain enumerations for JobPilot database models."""

from __future__ import annotations

from enum import StrEnum


class ConfidenceLevel(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NONE = "NONE"


class JobStatus(StrEnum):
    NEW = "NEW"
    SHORTLISTED = "SHORTLISTED"
    SKIPPED = "SKIPPED"
    EXPIRED = "EXPIRED"


class ScoreDecision(StrEnum):
    APPLY = "APPLY"
    SKIP = "SKIP"


class ApplicationStatus(StrEnum):
    DRAFTED = "DRAFTED"
    APPLIED = "APPLIED"
    RESPONDED = "RESPONDED"
    INTERVIEW = "INTERVIEW"
    REJECTED = "REJECTED"
    OFFER = "OFFER"
    CLOSED = "CLOSED"


class PortalApplyStatus(StrEnum):
    NOT_NEEDED = "NOT_NEEDED"
    MANUAL_NEEDED = "MANUAL_NEEDED"
    DONE = "DONE"


class DocumentKind(StrEnum):
    JD = "JD"
    RESUME_DOCX = "RESUME_DOCX"
    RESUME_PDF = "RESUME_PDF"
    RESUME_DIFF = "RESUME_DIFF"
    COVER_DOCX = "COVER_DOCX"
    COVER_PDF = "COVER_PDF"
    COVER_SHEET = "COVER_SHEET"
    EMAIL_EML = "EMAIL_EML"
    INTERVIEW_PREP = "INTERVIEW_PREP"
    NEGOTIATION_PREP = "NEGOTIATION_PREP"
    NOTES = "NOTES"
    REPLY = "REPLY"


class EmailDirection(StrEnum):
    OUT = "OUT"
    IN = "IN"


class EmailKind(StrEnum):
    APPLICATION = "APPLICATION"
    FOLLOW_UP = "FOLLOW_UP"
    REPLY_DRAFT = "REPLY_DRAFT"
    REPLY_IN = "REPLY_IN"


class EmailStatus(StrEnum):
    DRAFT = "DRAFT"
    SENT = "SENT"
    FAILED = "FAILED"
    BOUNCED = "BOUNCED"
    RECEIVED = "RECEIVED"


class ChangedBy(StrEnum):
    JOBPILOT = "JOBPILOT"
    CANDIDATE = "CANDIDATE"
