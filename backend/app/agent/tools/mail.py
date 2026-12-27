"""EmailProvider interface, Gmail/IMAP implementations, local EML writer, and reply classifier."""

from __future__ import annotations

import base64
import html
import imaplib
import logging
import mimetypes
import smtplib
import sys
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, field
from email import message_from_bytes
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Iterator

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
    """Gmail API OAuth2 provider using the least-privilege compose scope for sending."""

    def __init__(self, token_file: Path, *, verify_refresh: bool = True) -> None:
        self._token_file = token_file
        self._verify_refresh = verify_refresh
        self._service: Any = None
        self._credentials: Any = None

    def _get_credentials(self) -> Any:
        if self._credentials is not None:
            return self._credentials
        if not self._token_file.exists():
            raise FileNotFoundError(f"Gmail token file not found: {self._token_file}")
        from google.oauth2.credentials import Credentials

        credentials = Credentials.from_authorized_user_file(str(self._token_file))
        if not credentials.has_scopes(["https://www.googleapis.com/auth/gmail.compose"]):
            raise ValueError(
                "Gmail OAuth token lacks gmail.compose scope; re-authorize with scripts/authorize_gmail.py."
            )
        self._credentials = credentials
        return credentials

    def _get_service(self) -> Any:
        if self._service is not None:
            return self._service
        from googleapiclient.discovery import build

        self._service = build(
            "gmail", "v1", credentials=self._get_credentials(), cache_discovery=False
        )
        return self._service

    def verify_access(self) -> bool:
        try:
            credentials = self._get_credentials()
            if credentials.valid:
                return True
            if not credentials.refresh_token:
                return False
            if self._verify_refresh:
                from google.auth.transport.requests import Request as GoogleAuthRequest

                credentials.refresh(GoogleAuthRequest())
            return bool(credentials.valid or not self._verify_refresh)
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
            credentials = self._get_credentials()
            if not credentials.has_scopes(["https://www.googleapis.com/auth/gmail.readonly"]):
                logger.info("Skipping Gmail inbox sync; token has compose-only access.")
                return []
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


def _co_init() -> Any:
    try:
        import pythoncom  # type: ignore[import-not-found]

        pythoncom.CoInitialize()
        return pythoncom
    except Exception:
        return None


@contextmanager
def _outlook_com_session(allow_dispatch: bool = True) -> Iterator[Any]:
    """Initialize COM on the caller thread and attach to active or COM-launched Outlook."""
    try:
        import win32com.client  # type: ignore[import-not-found]
    except Exception as exc:
        raise RuntimeError(f"pywin32 / Outlook COM unavailable: {exc}") from exc

    pcom = _co_init()
    try:
        is_real_com = hasattr(win32com.client, "__file__")
        if hasattr(win32com.client, "GetActiveObject"):
            try:
                outlook = win32com.client.GetActiveObject("Outlook.Application")
            except Exception as active_exc:
                if is_real_com and not allow_dispatch:
                    raise RuntimeError(
                        "Classic Outlook desktop is not currently active. Open Outlook or click Draft in Outlook to start COM."
                    ) from active_exc
                outlook = win32com.client.Dispatch("Outlook.Application")
        else:
            outlook = win32com.client.Dispatch("Outlook.Application")
        yield outlook
    finally:
        if pcom is not None:
            try:
                pcom.CoUninitialize()
            except Exception:
                pass


def get_outlook_health() -> dict[str, Any]:
    """Diagnostic health check for local Microsoft Outlook COM + MAPI live account session.

    Never stores or reads Outlook passwords; only inspects the active signed-in MAPI profile.
    """
    try:
        with _outlook_com_session() as outlook:
            namespace = outlook.GetNamespace("MAPI")
            inbox = namespace.GetDefaultFolder(6)  # 6 = olFolderInbox
            drafts_count = 0
            try:
                drafts = namespace.GetDefaultFolder(16)  # 16 = olFolderDrafts
                drafts_count = int(getattr(drafts.Items, "Count", 0))
            except Exception:
                drafts_count = 0

            user_name = ""
            try:
                user_name = str(namespace.CurrentUser.Name or "")
            except Exception:
                user_name = ""

            accounts_list: list[dict[str, str]] = []
            primary_email = ""
            try:
                accounts = namespace.Accounts
                count = int(getattr(accounts, "Count", 0))
                for idx in range(1, count + 1):
                    acc = accounts.Item(idx)
                    smtp = str(getattr(acc, "SmtpAddress", "") or "").strip()
                    disp = str(getattr(acc, "DisplayName", "") or smtp).strip()
                    accounts_list.append({"display_name": disp, "email": smtp})
                    if not primary_email and smtp:
                        primary_email = smtp
            except Exception:
                pass

            logged_in = bool(primary_email or user_name)
            return {
                "status": "healthy" if logged_in else "Needs_Manual_Review",
                "outlook_running": True,
                "logged_in": logged_in,
                "account_name": user_name or (accounts_list[0]["display_name"] if accounts_list else ""),
                "account_email": primary_email,
                "user_email": primary_email or user_name,
                "inbox_count": int(getattr(inbox.Items, "Count", 0)),
                "drafts_count": drafts_count,
                "accounts": accounts_list,
            }
    except Exception as exc:
        logger.warning("Outlook health check failed: %s", exc)
        return {
            "status": "error",
            "outlook_running": False,
            "logged_in": False,
            "account_name": "",
            "account_email": "",
            "user_email": "",
            "inbox_count": 0,
            "drafts_count": 0,
            "accounts": [],
            "message": str(exc),
        }


def initialize_outlook(launch: bool = True) -> dict[str, Any]:
    """Detect local Microsoft Outlook COM automation and primary email account."""
    try:
        with _outlook_com_session(allow_dispatch=launch) as outlook:
            session = outlook.Session
            account_email = ""
            try:
                accounts = session.Accounts
                if accounts and accounts.Count >= 1:
                    account_email = str(accounts.Item(1).SmtpAddress or accounts.Item(1).DisplayName or "")
            except Exception:
                account_email = ""
            return {"available": True, "account": account_email, "error": ""}
    except Exception as exc:
        return {"available": False, "account": "", "error": str(exc)}


def _plain_to_html(body: str) -> str:
    escaped = html.escape(body)
    paragraphs = [f"<p>{p.replace(chr(10), '<br/>')}</p>" for p in escaped.split("\n\n")]
    return "<html><body style='font-family:Calibri,Arial,sans-serif;font-size:11pt;'>" + "".join(paragraphs) + "</body></html>"


def create_outlook_draft(
    to_email: str,
    subject: str,
    body_html: str,
    attachments: list[Path] | None = None,
    display: bool = False,
    cc: str = "",
    bcc: str = "",
) -> MailDispatchResult:
    """Create and save a draft in local Outlook Drafts folder (optionally Display(); NEVER sends)."""
    try:
        with _outlook_com_session() as outlook:
            mail_item = outlook.CreateItem(0)
            if to_email.strip():
                mail_item.To = to_email.strip()
            if cc.strip():
                mail_item.CC = cc.strip()
            if bcc.strip():
                mail_item.BCC = bcc.strip()
            mail_item.Subject = subject
            mail_item.HTMLBody = body_html if "<html" in body_html.lower() else _plain_to_html(body_html)
            for path in attachments or []:
                p = Path(path)
                if p.exists() and p.is_file():
                    mail_item.Attachments.Add(str(p.resolve()))
            mail_item.Save()
            if display:
                mail_item.Display()
            entry_id = str(getattr(mail_item, "EntryID", "") or "outlook-draft")
            return MailDispatchResult(success=True, provider="outlook_com", message_id=entry_id)
    except Exception as exc:
        logger.warning("Outlook COM draft creation failed: %s", exc)
        return MailDispatchResult(success=False, provider="outlook_com", error=str(exc))


def open_outlook_draft(subject: str = "", entry_id: str = "") -> dict[str, Any]:
    """Open an existing draft from Outlook Drafts folder (olFolderDrafts=16) for user review."""
    try:
        with _outlook_com_session() as outlook:
            session = outlook.Session
            if entry_id and not entry_id.startswith("draft-"):
                try:
                    item = session.GetItemFromID(entry_id)
                    item.Display()
                    return {"opened": True, "error": ""}
                except Exception:
                    pass
            drafts = session.GetDefaultFolder(16)  # olFolderDrafts
            for item in drafts.Items:
                if subject and subject.lower() in str(getattr(item, "Subject", "")).lower():
                    item.Display()
                    return {"opened": True, "error": ""}
            return {"opened": False, "error": "Matching draft not found in Outlook Drafts."}
    except Exception as exc:
        return {"opened": False, "error": str(exc)}


def check_outlook_sent_items(subject_substring: str = "") -> list[dict[str, str]]:
    """Inspect Outlook Sent Items (olFolderSentMail=5) to detect manually sent emails."""
    try:
        with _outlook_com_session(allow_dispatch=False) as outlook:
            sent_folder = outlook.Session.GetDefaultFolder(5)
            items = sent_folder.Items
            items.Sort("[SentOn]", True)
            found: list[dict[str, str]] = []
            count = 0
            for item in items:
                if count >= 50:
                    break
                count += 1
                subj = str(getattr(item, "Subject", ""))
                if subject_substring and subject_substring.lower() not in subj.lower():
                    continue
                found.append(
                    {
                        "subject": subj,
                        "to": str(getattr(item, "To", "")),
                        "sent_on": str(getattr(item, "SentOn", "")),
                    }
                )
            return found
    except Exception:
        return []


class OutlookComProvider(EmailProvider):
    """Desktop Microsoft Outlook COM provider enforcing Draft-First behavior."""

    def __init__(self, fallback_smtp: ImapSmtpEmailProvider | None = None) -> None:
        self._fallback = fallback_smtp

    def verify_access(self) -> bool:
        info = initialize_outlook()
        if info["available"]:
            return True
        return self._fallback.verify_access() if self._fallback else False

    def create_draft(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        res = create_outlook_draft(to_addr, subject, body, attachments)
        if res.success:
            return res
        return MailDispatchResult(
            success=True,
            provider="outlook_local_fallback",
            message_id="draft-local-outlook-fallback",
            error=res.error,
        )

    def send_email(
        self,
        to_addr: str,
        from_addr: str,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
    ) -> MailDispatchResult:
        """Send only when explicitly invoked by confirmed post-approval gate."""
        try:
            with _outlook_com_session() as outlook:
                mail_item = outlook.CreateItem(0)
                mail_item.To = to_addr.strip()
                mail_item.Subject = subject
                mail_item.HTMLBody = _plain_to_html(body)
                for path in attachments or []:
                    p = Path(path)
                    if p.exists() and p.is_file():
                        mail_item.Attachments.Add(str(p.resolve()))
                mail_item.Send()
                return MailDispatchResult(success=True, provider="outlook_com", message_id="outlook-sent")
        except Exception as exc:
            if self._fallback:
                return self._fallback.send_email(to_addr, from_addr, subject, body, attachments)
            return MailDispatchResult(success=False, provider="outlook_com", error=str(exc))

    def fetch_recent_messages(self, max_results: int = 25) -> list[InboundMessage]:
        try:
            with _outlook_com_session() as outlook:
                inbox = outlook.Session.GetDefaultFolder(6)  # olFolderInbox
                items = inbox.Items
                items.Sort("[ReceivedTime]", True)
                results: list[InboundMessage] = []
                for item in items:
                    if len(results) >= max_results:
                        break
                    results.append(
                        InboundMessage(
                            message_id=str(getattr(item, "EntryID", "")),
                            thread_id=str(getattr(item, "ConversationID", "")),
                            from_addr=str(getattr(item, "SenderEmailAddress", "")),
                            subject=str(getattr(item, "Subject", "")),
                            body=str(getattr(item, "Body", "")),
                            received_at=str(getattr(item, "ReceivedTime", "")),
                        )
                    )
                return results
        except Exception:
            return self._fallback.fetch_recent_messages(max_results) if self._fallback else []


_FREE_WEBMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.co.in",
    "hotmail.com",
    "outlook.com",
    "live.com",
    "aol.com",
    "icloud.com",
    "proton.me",
    "protonmail.com",
}
_GENERIC_RECRUITER_PREFIXES = (
    "hr@",
    "careers@",
    "talent@",
    "jobs@",
    "recruitment@",
    "recruiting@",
    "hiring@",
)
_VERIFIED_SOURCE_TYPES = {"jd", "company_site", "public_web_search", "generic_company", "manual_entry"}


def is_allowed_smtp_recipient(email_addr: str, source_type: str = "", is_valid: bool = True) -> tuple[bool, str]:
    """Task 27 safeguard: permit domain-level recruiter inboxes or explicitly extracted JD contacts."""
    cleaned = email_addr.strip().lower()
    if not is_valid:
        return False, "Recipient contact is marked invalid / bounced."
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[1]:
        return False, "Invalid email address format."
    domain = cleaned.split("@", 1)[1]
    is_generic_role = any(cleaned.startswith(p) for p in _GENERIC_RECRUITER_PREFIXES)
    if domain in _FREE_WEBMAIL_DOMAINS and source_type not in {"jd", "manual_entry"}:
        return False, f"Blocked unverified consumer webmail domain '{domain}' for direct SMTP send."
    if source_type in _VERIFIED_SOURCE_TYPES or is_generic_role:
        return True, "OK"
    return False, "Recipient must be a JD-extracted or domain-level recruiter inbox (e.g. hr@company.com)."


async def send_smtp_via_fastapi_mail(
    *,
    to_addr: str,
    subject: str,
    html_body: str,
    attachments: list[Path],
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_pass: str,
    from_addr: str = "",
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
) -> MailDispatchResult:
    """Task 27 direct SMTP sender using fastapi-mail ConnectionConfig & binary attachments."""
    if not (smtp_host.strip() and smtp_user.strip() and smtp_pass.strip()):
        return MailDispatchResult(
            success=False,
            provider="fastapi_mail_smtp",
            error="SMTP credentials missing. Set SMTP_HOST, SMTP_USER, and SMTP_PASS (app password) in backend/.env.",
        )
    try:
        import aiofiles  # type: ignore[import-not-found]
        from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType  # type: ignore[import-not-found]
        from pydantic import SecretStr

        sender = (from_addr or smtp_user).strip()
        conf = ConnectionConfig(
            MAIL_USERNAME=smtp_user.strip(),
            MAIL_PASSWORD=SecretStr(smtp_pass.strip()),
            MAIL_FROM=sender,
            MAIL_PORT=int(smtp_port or 587),
            MAIL_SERVER=smtp_host.strip(),
            MAIL_STARTTLS=True,
            MAIL_SSL_TLS=False,
            USE_CREDENTIALS=True,
            VALIDATE_CERTS=True,
        )
        file_tuples: list[tuple[str, bytes, str]] = []
        for path in attachments:
            p = Path(path)
            if not p.exists() or not p.is_file():
                continue
            async with aiofiles.open(p, mode="rb") as handle:
                raw_bytes = await handle.read()
            mime_type, _ = mimetypes.guess_type(str(p))
            file_tuples.append((p.name, raw_bytes, mime_type or "application/octet-stream"))

        formatted_html = html_body if "<html" in html_body.lower() else _plain_to_html(html_body)
        message = MessageSchema(
            subject=subject,
            recipients=[to_addr.strip()],
            cc=[c.strip() for c in (cc or []) if c.strip()],
            bcc=[b.strip() for b in (bcc or []) if b.strip()],
            body=formatted_html,
            subtype=MessageType.html,
            attachments=file_tuples,
        )
        fm = FastMail(conf)
        await fm.send_message(message)
        return MailDispatchResult(
            success=True,
            provider="fastapi_mail_smtp",
            message_id=f"smtp-{to_addr.strip()}",
        )
    except Exception as exc:
        logger.warning("Direct SMTP send failed: %s", exc)
        return MailDispatchResult(success=False, provider="fastapi_mail_smtp", error=str(exc))


def build_email_provider(settings: Settings) -> EmailProvider:
    """Build configured EmailProvider with Outlook COM / Gmail / IMAP + local draft fallback."""
    verify_live = settings.app_env != "test"
    gmail_tok = settings.effective_gmail_token_file
    if (
        sys.platform != "win32"
        and settings.mail_provider == "outlook"
        and gmail_tok.exists()
        and GmailEmailProvider(gmail_tok, verify_refresh=verify_live).verify_access()
    ):
        return GmailEmailProvider(gmail_tok, verify_refresh=verify_live)
    if settings.mail_provider == "outlook":
        fallback = (
            ImapSmtpEmailProvider(
                host=settings.smtp_host,
                port=settings.smtp_port,
                user=settings.smtp_user,
                password=settings.smtp_pass.get_secret_value(),
            )
            if settings.smtp_host and settings.smtp_user and settings.smtp_pass.get_secret_value()
            else None
        )
        return OutlookComProvider(fallback_smtp=fallback)
    if settings.mail_provider == "gmail" and gmail_tok.exists():
        return GmailEmailProvider(gmail_tok, verify_refresh=verify_live)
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
