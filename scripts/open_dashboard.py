#!/usr/bin/env python3
"""Open the deployed Cloud Run (or local) JobPilot UI pre-authenticated from .env / secrets.txt."""

from __future__ import annotations

import argparse
import re
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLOUD_URL = "https://jobpilot-frontend-bgtpj67fha-el.a.run.app"
DEFAULT_LOCAL_URL = "http://localhost:5173"
_API_KEY_RE = re.compile(r"^\s*(?:export\s+)?API_KEY\s*=\s*(.+?)\s*$", re.IGNORECASE)


def find_api_key() -> str:
    """Read API_KEY from secrets.txt, backend/.env, or root .env without printing it."""
    for candidate in (ROOT / "secrets.txt", ROOT / "backend" / ".env", ROOT / ".env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8-sig").splitlines():
            match = _API_KEY_RE.match(line)
            if not match:
                continue
            value = match.group(1).split("#", 1)[0].strip().strip("\"'")
            if value:
                return value
    raise SystemExit("Could not find API_KEY in secrets.txt, backend/.env, or .env.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open JobPilot dashboard already authenticated.")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Open http://localhost:5173 instead of Cloud Run.",
    )
    parser.add_argument(
        "--url",
        default="",
        help="Override frontend URL.",
    )
    args = parser.parse_args(argv)

    base_url = (args.url.strip() or (DEFAULT_LOCAL_URL if args.local else DEFAULT_CLOUD_URL)).rstrip("/")
    api_key = find_api_key()
    target = f"{base_url}/#api_key={urllib.parse.quote(api_key, safe='')}"
    webbrowser.open(target, new=2)
    print(f"Opened {base_url} in your default browser with authenticated URL fragment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
