"""Authorize Gmail sending with the minimum Gmail compose scope."""

from __future__ import annotations

import argparse
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ["https://www.googleapis.com/auth/gmail.compose"]


def _find_credentials(explicit: Path) -> Path:
    if explicit.is_file():
        return explicit
    candidates = [
        ROOT / "credentials.json",
        ROOT / "backend" / "secrets" / "gmail_credentials.json",
        *sorted(ROOT.glob("client_secret_*.json")),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "OAuth client credentials not found (checked credentials.json, "
        "backend/secrets/gmail_credentials.json, and client_secret_*.json).\n"
        "Create a Desktop App OAuth Client ID in Google Cloud Console:\n"
        "  https://console.cloud.google.com/apis/credentials?project=project-5a8ddd45-8003-48cf-807\n"
        "Download the JSON and save it as credentials.json in the project root, then rerun."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Authorize JobPilot Gmail sending.")
    parser.add_argument("--credentials", type=Path, default=ROOT / "credentials.json")
    parser.add_argument(
        "--token",
        type=Path,
        default=ROOT / "backend" / "secrets" / "gmail_token.json",
    )
    args = parser.parse_args()

    creds_path = _find_credentials(args.credentials)
    credentials = InstalledAppFlow.from_client_secrets_file(
        str(creds_path), scopes=SCOPE
    ).run_local_server(port=0, access_type="offline", prompt="consent")
    args.token.parent.mkdir(parents=True, exist_ok=True)
    args.token.write_text(credentials.to_json(), encoding="utf-8")
    print(f"Gmail compose authorization saved to {args.token}")


if __name__ == "__main__":
    main()
