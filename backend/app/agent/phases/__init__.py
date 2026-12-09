"""Phase modules (Phases 0-10) for JobPilot daily run orchestrator."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools.fetch import WebFetcher
from app.agent.tools.mail import EmailProvider
from app.agent.tools.search import SearchProvider
from app.config import Settings
from app.models import CandidateProfile, Job, JobScore, Run, RunEvent
from app.services.gemini_client import GeminiClient
from app.utils.time_ist import utc_now_iso


@dataclass
class RunContext:
    """Shared execution state passed across Phases 0-10."""

    db: Session
    settings: Settings
    run: Run
    send_mode: str
    search_provider: SearchProvider
    mail_provider: EmailProvider
    fetcher: WebFetcher
    gemini: GeminiClient
    ledger: dict[str, Any] = field(default_factory=dict)
    profile: CandidateProfile | None = None
    run_log_path: Path | None = None
    counts: dict[str, int] = field(
        default_factory=lambda: {
            "found": 0,
            "shortlisted": 0,
            "docs_ready": 0,
            "drafts": 0,
            "sent": 0,
            "skipped": 0,
            "replies_processed": 0,
            "follow_ups": 0,
        }
    )
    errors: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    urgent_replies: list[dict[str, str]] = field(default_factory=list)
    follow_ups_created: list[dict[str, str]] = field(default_factory=list)
    manual_apply_jobs: list[dict[str, str]] = field(default_factory=list)
    candidate_jobs: list[Job] = field(default_factory=list)
    shortlisted: list[tuple[Job, JobScore]] = field(default_factory=list)
    skill_gaps: dict[str, list[int]] = field(default_factory=dict)

    def log_event(
        self,
        phase: str,
        message: str,
        level: str = "INFO",
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Persist a structured RunEvent row."""
        self.db.add(
            RunEvent(
                run_id=self.run.id,
                level=level,
                phase=phase,
                message=message,
                payload_json=payload or {},
                at=utc_now_iso(),
            )
        )
        self.db.flush()
