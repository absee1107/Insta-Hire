from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

deploy_gcp = importlib.import_module("deploy_gcp")


def test_dotenv_parser_keeps_quoted_values_and_cron_spaces(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'API_KEY="quoted # value" # comment\nSCHEDULE_CRON=0 7 * * * # daily\nTOKEN=unquoted#tag\n',
        encoding="utf-8",
    )

    assert deploy_gcp.parse_env_file(env_file) == {
        "API_KEY": "quoted # value",
        "SCHEDULE_CRON": "0 7 * * *",
        "TOKEN": "unquoted#tag",
    }


def test_api_key_update_replaces_duplicates_without_touching_other_values(
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "API_KEY=old\nOTHER_SECRET=preserve-me\nAPI_KEY=duplicate\n",
        encoding="utf-8",
    )

    deploy_gcp.update_api_key_file(env_file, "new-generated-key")

    assert env_file.read_text(encoding="utf-8").splitlines() == [
        "API_KEY=new-generated-key",
        "OTHER_SECRET=preserve-me",
    ]


def test_environment_flag_escapes_gcloud_delimiters() -> None:
    assert deploy_gcp.env_flag({"FIRST": "a,b", "SECOND": r"path\value"}) == (
        r"FIRST=a\,b,SECOND=path\\value"
    )


def test_cloud_build_identity_is_extracted_from_nested_response() -> None:
    assert (
        deploy_gcp.find_service_account(
            {
                "serviceAccount": {
                    "name": (
                        "projects/demo/serviceAccounts/123456789@cloudbuild.gserviceaccount.com"
                    )
                }
            }
        )
        == "123456789@cloudbuild.gserviceaccount.com"
    )


def test_new_scheduler_is_paused_before_configured_schedule_is_applied(
    monkeypatch,
) -> None:
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(
        deploy_gcp,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 1),
    )
    monkeypatch.setattr(
        deploy_gcp,
        "gcloud",
        lambda *args, **kwargs: calls.append(args),
    )

    deploy_gcp.configure_scheduler(
        "demo-project",
        "asia-south1",
        "jobpilot-search-agent",
        "jobpilot-search-daily",
        "0 7 * * *",
        "Asia/Kolkata",
        "123456789-compute@developer.gserviceaccount.com",
    )

    assert calls[0][0:3] == ("scheduler", "jobs", "create")
    assert f"--schedule={deploy_gcp.PENDING_SCHEDULER_CRON}" in calls[0]
    assert calls[1][0:3] == ("scheduler", "jobs", "pause")
    assert calls[2][0:3] == ("scheduler", "jobs", "update")
    assert "--schedule=0 7 * * *" in calls[2]
    assert f"--description={deploy_gcp.ACTIVE_SCHEDULER_DESCRIPTION}" in calls[2]
