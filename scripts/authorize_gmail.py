"""Authorize Gmail sending with the minimum Gmail compose scope."""

from __future__ import annotations

import argparse
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ["https://www.googleapis.com/auth/gmail.compose"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Authorize JobPilot Gmail sending.")
    parser.add_argument("--credentials", type=Path, default=ROOT / "credentials.json")
    parser.add_argument(
        "--token",
        type=Path,
        default=ROOT / "backend" / "secrets" / "gmail_token.json",
    )
    args = parser.parse_args()

    if not args.credentials.is_file():
        raise FileNotFoundError(
            f"OAuth client credentials not found: {args.credentials}. "
            "Download a Desktop OAuth client from Google Cloud Console."
        )
    credentials = InstalledAppFlow.from_client_secrets_file(
        str(args.credentials), scopes=SCOPE
    ).run_local_server(port=0, access_type="offline", prompt="consent")
    args.token.parent.mkdir(parents=True, exist_ok=True)
    args.token.write_text(credentials.to_json(), encoding="utf-8")
    print(f"Gmail compose authorization saved to {args.token}")


if __name__ == "__main__":
    main()
