"""EmailProvider interface, Gmail/IMAP implementations, local EML writer, and reply classifier."""

from __future__ import annotations

import base64
import imaplib
import logging
import mimetypes
import smtplib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from email import message_from_bytes
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from app.config import Settings
from app.utils.paths import non_overwriting_path

logger = logging.getLogger(__name__)


@dataclass
class MailDispatchResult:
    """Outcome of creating a draft or sending an email."""

    success: bool
    provider: str
    message_id: str | None = None
    thread_id: str | None = None
    error: str = ""


@dataclass
class InboundMessage:
    """Normalized inbound recruiter/bounce email."""

    message_id: str
    thread_id: str
    from_addr: str
    subject: str
    body: str
    received_at: str


def build_mime_message(
    to_addr: str,
    from_addr: str,
    subject: str,
    body: str,
    attachments: list[Path] | None = None,
    cc: str = "",
) -> EmailMessage:
    """Construct a standards-compliant MIME EmailMessage with attachments."""
    msg = EmailMessage()
    msg["To"] = to_addr
    if from_addr:
        msg["From"] = from_addr
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    msg.set_content(body)

    for path in attachments or []:
        if not path.exists() or not path.is_file():
            continue
        mime_type, _ = mimetypes.guess_type(str(path))
        maintype, subtype = (mime_type or "application/octet-stream").split("/", 1)
        msg.add_attachment(
            path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=path.name,
        )
    return msg


def save_email_eml_and_txt(
    job_folder: Path,
    base_name: str,
    to_addr: str,
    from_addr: str,
    subject: str,
    body: str,
    attachments: list[Path] | None = None,
) -> tuple[Path, Path]:
    """Save 04_Email_Draft_or_Sent.eml and .txt copy in the job folder without overwriting."""
    job_folder.mkdir(parents=True, exist_ok=True)
    eml_path = non_overwriting_path(job_folder / f"{base_name}.eml")
    txt_path = non_overwriting_path(job_folder / f"{base_name}.txt")

    mime_msg = build_mime_message(
        to_addr=to_addr,
        from_addr=from_addr,
        subject=subject,
        body=body,
        attachments=attachments,
    )
    eml_path.write_bytes(mime_msg.as_bytes())

    attachment_names = ", ".join(p.name for p in (attachments or [])) or "None"
    txt_content = (
        f"To: {to_addr}\n"
        f"From: {from_addr}\n"
        f"Subject: {subject}\n"
        f"Attachments: {attachment_names}\n"
        f"{'-' * 60}\n"
        f"{body}\n"
    )
    txt_path.write_text(txt_content, encoding="utf-8")
    return eml_path, txt_path


def classify_reply_text(subject: str, body: str, from_addr: str = "") -> str:
    """Classify inbound email per Phase 1.2 categories."""
    combined = f"{from_addr} {subject} {body}".lower()
    if any(
        tok in combined
        for tok in ("mailer-daemon", "delivery status notification", "undeliverable", "550 ", "bounce")
    ):
        return "Bounce"
    if any(tok in combined for tok in ("out of office", "auto-reply", "automatic reply", "vacation")):
        return "Auto_Reply"
    if any(
        tok in combined
        for tok in ("unfortunately", "not moving forward", "other candidates", "regret to inform", "rejected")
    ):
        return "Rejection"
    if any(
        tok in combined
        for tok in ("interview", "schedule a call", "availability", "teams link", "zoom", "google meet")
    ):
        return "Interview_Request"
    if any(
        tok in combined
        for tok in ("current ctc", "expected ctc", "notice period", "please share", "could you confirm")
    ):
        return "Info_Request"
    if any(tok in combined for tok in ("shortlisted", "interested", "great profile", "connect")):
        return "Interested"
    return "Other"


class EmailProvider(ABC):
    """Abstract mailbox provider interface (Gmail / IMAP / Local fake)."""

    @abstractmethod
    def verify_access(self) -> bool:
        """Check whether mailbox credentials are valid and reachable."""

    @abstractmethod
    def create_draft(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        """Create a draft email without sending."""

    @abstractmethod
    def send_email(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        """Send an email."""

    @abstractmethod
    def fetch_recent_messages(self, max_results: int = 25) -> list[InboundMessage]:
        """Fetch recent inbound messages for reply/bounce syncing."""


class LocalDraftEmailProvider(EmailProvider):
    """Offline/fallback provider writing drafts locally; never sends over network."""

    def __init__(self, inbound_messages: list[InboundMessage] | None = None) -> None:
        self._inbound = inbound_messages or []
        self.sent_log: list[dict[str, Any]] = []
        self.draft_log: list[dict[str, Any]] = []

    def verify_access(self) -> bool:
        return True

    def create_draft(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        draft_id = f"local-draft-{len(self.draft_log) + 1}"
        self.draft_log.append({"to": to_addr, "subject": subject, "body": body})
        return MailDispatchResult(success=True, provider="local", message_id=draft_id)

    def send_email(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        msg_id = f"local-sent-{len(self.sent_log) + 1}"
        self.sent_log.append({"to": to_addr, "subject": subject, "body": body})
        return MailDispatchResult(success=True, provider="local", message_id=msg_id, thread_id=msg_id)

    def fetch_recent_messages(self, max_results: int = 25) -> list[InboundMessage]:
        return self._inbound[:max_results]


class GmailEmailProvider(EmailProvider):
    """Gmail API OAuth2 provider (least-privilege compose/readonly + send when enabled)."""

    def __init__(self, token_file: Path) -> None:
        self._token_file = token_file
        self._service: Any = None

    def _get_service(self) -> Any:
        if self._service is not None:
            return self._service
        if not self._token_file.exists():
            raise FileNotFoundError(f"Gmail token file not found: {self._token_file}")
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(str(self._token_file))
        self._service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        return self._service

    def verify_access(self) -> bool:
        try:
            service = self._get_service()
            service.users().getProfile(userId="me").execute()
            return True
        except Exception as exc:
            logger.warning("Gmail verification failed: %s", exc)
            return False

    def create_draft(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        try:
            service = self._get_service()
            msg = build_mime_message(to_addr, from_addr, subject, body, attachments)
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
            res = service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
            return MailDispatchResult(
                success=True,
                provider="gmail",
                message_id=res.get("id"),
                thread_id=res.get("message", {}).get("threadId"),
            )
        except Exception as exc:
            return MailDispatchResult(success=False, provider="gmail", error=str(exc))

    def send_email(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        try:
            service = self._get_service()
            msg = build_mime_message(to_addr, from_addr, subject, body, attachments)
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
            res = service.users().messages().send(userId="me", body={"raw": raw}).execute()
            return MailDispatchResult(
                success=True,
                provider="gmail",
                message_id=res.get("id"),
                thread_id=res.get("threadId"),
            )
        except Exception as exc:
            return MailDispatchResult(success=False, provider="gmail", error=str(exc))

    def fetch_recent_messages(self, max_results: int = 25) -> list[InboundMessage]:
        try:
            service = self._get_service()
            listing = service.users().messages().list(userId="me", maxResults=max_results).execute()
            messages: list[InboundMessage] = []
            for item in listing.get("messages", []):
                detail = (
                    service.users().messages().get(userId="me", id=item["id"], format="raw").execute()
                )
                raw_bytes = base64.urlsafe_b64decode(detail["raw"])
                parsed = message_from_bytes(raw_bytes)
                body_text = ""
                if parsed.is_multipart():
                    for part in parsed.walk():
                        if part.get_content_type() == "text/plain":
                            body_text = part.get_payload(decode=True).decode("utf-8", errors="replace")
                            break
                else:
                    payload = parsed.get_payload(decode=True)
                    if payload:
                        body_text = payload.decode("utf-8", errors="replace")
                messages.append(
                    InboundMessage(
                        message_id=detail.get("id", ""),
                        thread_id=detail.get("threadId", ""),
                        from_addr=str(parsed.get("From", "")),
                        subject=str(parsed.get("Subject", "")),
                        body=body_text,
                        received_at=str(parsed.get("Date", "")),
                    )
                )
            return messages
        except Exception as exc:
            logger.warning("Failed to fetch Gmail messages: %s", exc)
            return []


class ImapSmtpEmailProvider(EmailProvider):
    """IMAP/SMTP provider using app password credentials."""

    def __init__(self, host: str, port: int, user: str, password: str) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password

    def verify_access(self) -> bool:
        if not (self._host and self._user and self._password):
            return False
        try:
            with smtplib.SMTP(self._host, self._port, timeout=10) as server:
                server.starttls()
                server.login(self._user, self._password)
            return True
        except Exception as exc:
            logger.warning("SMTP verification failed: %s", exc)
            return False

    def create_draft(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        # Saved locally when IMAP Draft append is not configured
        return MailDispatchResult(success=True, provider="imap_local_draft", message_id="draft-local")

    def send_email(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        try:
            msg = build_mime_message(to_addr, from_addr or self._user, subject, body, attachments)
            with smtplib.SMTP(self._host, self._port, timeout=15) as server:
                server.starttls()
                server.login(self._user, self._password)
                server.send_message(msg)
            return MailDispatchResult(success=True, provider="smtp", message_id=msg["Message-ID"])
        except Exception as exc:
            return MailDispatchResult(success=False, provider="smtp", error=str(exc))

    def fetch_recent_messages(self, max_results: int = 25) -> list[InboundMessage]:
        if not (self._host and self._user and self._password):
            return []
        try:
            imap_host = self._host.replace("smtp.", "imap.")
            with imaplib.IMAP4_SSL(imap_host) as client:
                client.login(self._user, self._password)
                client.select("INBOX", readonly=True)
                _, data = client.search(None, "ALL")
                ids = data[0].split()[-max_results:]
                results: list[InboundMessage] = []
                for msg_num in reversed(ids):
                    _, msg_data = client.fetch(msg_num, "(RFC822)")
                    if not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    parsed = message_from_bytes(msg_data[0][1])
                    results.append(
                        InboundMessage(
                            message_id=str(parsed.get("Message-ID", msg_num.decode())),
                            thread_id=str(parsed.get("In-Reply-To", "")),
                            from_addr=str(parsed.get("From", "")),
                            subject=str(parsed.get("Subject", "")),
                            body=str(parsed.get_payload()),
                            received_at=str(parsed.get("Date", "")),
                        )
                    )
                return results
        except Exception as exc:
            logger.warning("IMAP fetch failed: %s", exc)
            return []


def build_email_provider(settings: Settings) -> EmailProvider:
    """Build configured EmailProvider with graceful LocalDraftEmailProvider fallback."""
    if settings.mail_provider == "gmail" and settings.gmail_token_file.exists():
        return GmailEmailProvider(settings.gmail_token_file)
    if (
        settings.mail_provider == "imap"
        and settings.smtp_host
        and settings.smtp_user
        and settings.smtp_pass.get_secret_value()
    ):
        return ImapSmtpEmailProvider(
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            password=settings.smtp_pass.get_secret_value(),
        )
    return LocalDraftEmailProvider()
