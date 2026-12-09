"""Filesystem path safety, sanitization, and non-overwriting helpers."""

import re
from pathlib import Path

_UNSAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9_]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")


def sanitize_segment(value: str, max_length: int = 64) -> str:
    """Sanitize a folder/file segment to letters, digits, and underscores."""
    cleaned = _UNSAFE_SEGMENT_RE.sub("_", value.strip())
    cleaned = _MULTI_UNDERSCORE_RE.sub("_", cleaned).strip("_")
    if not cleaned:
        cleaned = "item"
    return cleaned[:max_length].rstrip("_") or "item"


def build_artifact_filename(
    full_name: str,
    company: str,
    job_title: str,
    yyyymmdd: str,
    ext: str,
) -> str:
    """Build `{FullName}_{Company}_{JobTitle}_{YYYYMMDD}.ext` capped at 100 chars."""
    clean_ext = ext.lstrip(".")
    suffix = f"_{yyyymmdd}.{clean_ext}"
    max_stem_len = max(10, 100 - len(suffix))
    parts = [
        sanitize_segment(full_name, max_length=28),
        sanitize_segment(company, max_length=28),
        sanitize_segment(job_title, max_length=32),
    ]
    stem = "_".join(parts)[:max_stem_len].rstrip("_")
    return f"{stem}{suffix}"


def non_overwriting_path(target: Path) -> Path:
    """Return target if unused, otherwise append _v2, _v3, ... without overwriting."""
    if not target.exists():
        return target
    version = 2
    while True:
        candidate = target.with_name(f"{target.stem}_v{version}{target.suffix}")
        if not candidate.exists():
            return candidate
        version += 1


def resolve_under_base(base_dir: Path, relative_or_child: Path | str) -> Path:
    """Resolve a path and raise ValueError if it escapes base_dir."""
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / Path(relative_or_child)).resolve()
    try:
        candidate.relative_to(base_resolved)
    except ValueError as exc:
        raise ValueError("Path escapes allowed base directory") from exc
    return candidate
