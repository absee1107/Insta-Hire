"""UTC storage and Asia/Kolkata (IST) display time helpers."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return utc_now().isoformat()


def to_ist(dt: datetime | str) -> datetime:
    """Convert a datetime or ISO-8601 string to Asia/Kolkata timezone."""
    if isinstance(dt, str):
        parsed = datetime.fromisoformat(dt)
    else:
        parsed = dt
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(IST)


def format_ist(dt: datetime | str, fmt: str = "%Y-%m-%d %H:%M IST") -> str:
    """Format a datetime or ISO-8601 string in IST."""
    return to_ist(dt).strftime(fmt)
