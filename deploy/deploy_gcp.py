#!/usr/bin/env python3
"""Build and deploy JobPilot to Cloud Run using Artifact Registry and gcloud."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
PROJECT_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
ACCOUNT_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.gserviceaccount\.com")
PLACEHOLDER_API_KEYS = {"change-me", "your-api-key", "replace-me"}
PENDING_SCHEDULER_DESCRIPTION = "JobPilot scheduler pending Dashboard approval"
ACTIVE_SCHEDULER_DESCRIPTION = "JobPilot daily job"
PENDING_SCHEDULER_CRON = "0 0 1 1 *"
REQUIRED_APIS = (
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "clouddeploy.googleapis.com",
    "cloudscheduler.googleapis.com",
    "compute.googleapis.com",
    "gmail.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
)


class DeployError(RuntimeError):
    """A deployment or preflight step failed with an actionable message."""


def parse_env_file(path: Path) -> dict[str, str]:
    """Read dotenv assignments without executing the file as shell code."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values

    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue

        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue

        raw_value = raw_value.strip()
        if raw_value.startswith(("'", '"')):
            try:
                parsed = shlex.split(raw_value, comments=True, posix=True)
            except ValueError as exc:
                raise DeployError(
                    f"Invalid quoted value in {path.name}:{line_number}."
                ) from exc
            value = parsed[0] if parsed else ""
        else:
            value = re.split(r"\s+#", raw_value, maxsplit=1)[0].strip()
            if value.startswith("#"):
                value = ""
        values[key] = value
    return values


def load_config() -> dict[str, str]:
    """Apply process environment over backend/.env over the root .env."""
    values = parse_env_file(ROOT / ".env")
    values.update(parse_env_file(BACKEND / ".env"))
    values.update({key: value for key, value in os.environ.items()})
    return values


def run(
    command: list[str],
    *,
    input_bytes: bytes | None = None,
    capture_output: bool = False,
    allow_failure: bool = False,
) -> subprocess.CompletedProcess[bytes]:
    resolved_executable = shutil.which(command[0])
    if resolved_executable:
        command = [resolved_executable, *command[1:]]

    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            input=input_bytes,
            stdout=subprocess.PIPE if capture_output else None,
            stderr=subprocess.PIPE if capture_output else None,
            check=False,
        )
    except FileNotFoundError as exc:
        raise DeployError(f"Required executable was not found: {command[0]}") from exc

    if result.returncode and not allow_failure:
        detail = ""
        if result.stderr:
            detail = result.stderr.decode("utf-8", errors="replace").strip()
        command_name = " ".join(command[:3])
        message = f"Command failed ({result.returncode}): {command_name}"
        if detail:
            message += f"\n{detail}"
        raise DeployError(message)
    return result


def gcloud(
    *args: str,
    input_bytes: bytes | None = None,
    capture_output: bool = False,
    allow_failure: bool = False,
) -> str:
    result = run(
        ["gcloud", *args],
        input_bytes=input_bytes,
        capture_output=capture_output,
        allow_failure=allow_failure,
    )
    if not capture_output or result.stdout is None:
        return ""
    return result.stdout.decode("utf-8", errors="replace").strip()


def require_value(config: dict[str, str], key: str, message: str) -> str:
    value = config.get(key, "").strip()
    if not value:
        raise DeployError(message)
    return value


def choose_project(config: dict[str, str], argument: str | None) -> str:
    project_id = (
        argument
        or config.get("PROJECT_ID", "").strip()
        or config.get("GCP_PROJECT_ID", "").strip()
    )
    if project_id:
        return project_id

    configured_project = gcloud("config", "get-value", "project", capture_output=True)
    project_id = configured_project.strip()
    if project_id == "(unset)":
        project_id = ""
    if not project_id:
        raise DeployError(
            "No GCP project selected. Pass --project PROJECT_ID, set GCP_PROJECT_ID, "
            "or run `gcloud config set project PROJECT_ID`."
        )
    return project_id


def get_json(command: tuple[str, ...]) -> dict[str, Any]:
    output = gcloud(*command, "--format=json", capture_output=True)
    try:
        result = json.loads(output)
    except json.JSONDecodeError as exc:
        raise DeployError(
            f"Expected JSON output from gcloud {' '.join(command[:3])}."
        ) from exc
    if not isinstance(result, dict):
        raise DeployError(f"Unexpected response from gcloud {' '.join(command[:3])}.")
    return result


def active_account() -> str:
    account = gcloud(
        "auth",
        "list",
        "--filter=status:ACTIVE",
        "--format=value(account)",
        capture_output=True,
    )
    if not account:
        raise DeployError(
            "No active gcloud account. Run `gcloud auth login` and retry."
        )
    return account.splitlines()[0].strip()


def ensure_project_access(project_id: str) -> tuple[str, str]:
    project = get_json(("projects", "describe", project_id))
    project_number = str(project.get("projectNumber", "")).strip()
    if project.get("lifecycleState") != "ACTIVE" or not project_number:
        raise DeployError(
            f"GCP project {project_id} is not active or has no project number."
        )

    billing = get_json(("billing", "projects", "describe", project_id))
    if billing.get("billingEnabled") is not True:
        raise DeployError(f"Billing is not enabled for GCP project {project_id}.")
    return project_number, str(project.get("projectId", project_id))


def validate_api_key(config: dict[str, str], generate: bool, check_only: bool) -> str:
    api_key = config.get("API_KEY", "").strip()
    if api_key and api_key.lower() not in PLACEHOLDER_API_KEYS:
        if len(api_key) < 24:
            raise DeployError(
                "API_KEY must be at least 24 characters. Set a strong value in .env."
            )
        return api_key

    if not generate:
        raise DeployError(
            "API_KEY is missing or still a sample placeholder. Set a unique key in root .env "
            "or backend/.env. To generate and save one locally, rerun with --generate-api-key."
        )
    if check_only:
        raise DeployError("--generate-api-key cannot be used with --check.")

    api_key = secrets.token_urlsafe(48)
    update_api_key_file(ROOT / ".env", api_key)
    backend_env = BACKEND / ".env"
    if backend_env.is_file():
        update_api_key_file(backend_env, api_key)
    config["API_KEY"] = api_key
    print("Generated a new API_KEY and saved it to ignored .env file(s).")
    return api_key


def update_api_key_file(path: Path, api_key: str) -> None:
    """Persist a generated key without printing it or replacing unrelated settings."""
    original = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    lines = original.splitlines()
    pattern = re.compile(r"^\s*(?:export\s+)?API_KEY\s*=")
    replacement = f"API_KEY={api_key}"
    updated: list[str] = []
    replaced = False
    for line in lines:
        if pattern.match(line):
            if not replaced:
                updated.append(replacement)
                replaced = True
        else:
            updated.append(line)
    if not replaced:
        if updated and updated[-1]:
            updated.append("")
        updated.append(replacement)

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temp_file:
        temp_file.write("\n".join(updated) + "\n")
        temp_path = Path(temp_file.name)
    try:
        if os.name != "nt":
            temp_path.chmod(0o600)
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def secret_name(config: dict[str, str], variable: str, default: str) -> str:
    return config.get(f"{variable}_SECRET", "").strip() or default


def secret_exists(name: str, project_id: str) -> bool:
    return (
        run(
            ["gcloud", "secrets", "describe", name, f"--project={project_id}"],
            capture_output=True,
            allow_failure=True,
        ).returncode
        == 0
    )


def ensure_secret(name: str, value: bytes, project_id: str) -> None:
    if not secret_exists(name, project_id):
        gcloud(
            "secrets",
            "create",
            name,
            "--replication-policy=automatic",
            f"--project={project_id}",
            "--quiet",
        )
    gcloud(
        "secrets",
        "versions",
        "add",
        name,
        "--data-file=-",
        f"--project={project_id}",
        input_bytes=value,
    )


def service_account_email(name: str, project_id: str) -> str:
    return f"{name}@{project_id}.iam.gserviceaccount.com"


def ensure_service_account(name: str, project_id: str) -> str:
    email = service_account_email(name, project_id)
    result = run(
        [
            "gcloud",
            "iam",
            "service-accounts",
            "describe",
            email,
            f"--project={project_id}",
        ],
        capture_output=True,
        allow_failure=True,
    )
    if result.returncode:
        gcloud(
            "iam",
            "service-accounts",
            "create",
            name,
            f"--display-name={name}",
            f"--project={project_id}",
            "--quiet",
        )
    return email


def add_project_role(project_id: str, member: str, role: str) -> None:
    gcloud(
        "projects",
        "add-iam-policy-binding",
        project_id,
        f"--member={member}",
        f"--role={role}",
        "--condition=None",
        "--quiet",
    )


def add_service_account_role(
    project_id: str,
    service_account: str,
    member: str,
    role: str,
) -> None:
    gcloud(
        "iam",
        "service-accounts",
        "add-iam-policy-binding",
        service_account,
        f"--project={project_id}",
        f"--member={member}",
        f"--role={role}",
        "--quiet",
    )


def add_secret_binding(project_id: str, secret: str, member: str) -> None:
    gcloud(
        "secrets",
        "add-iam-policy-binding",
        secret,
        f"--project={project_id}",
        f"--member={member}",
        "--role=roles/secretmanager.secretAccessor",
        "--quiet",
    )


def escape_env_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace(",", "\\,")


def env_flag(environment: dict[str, str]) -> str:
    return ",".join(
        f"{key}={escape_env_value(value)}" for key, value in environment.items()
    )


def secrets_flag(bindings: dict[str, str]) -> str:
    return ",".join(f"{key}={value}:latest" for key, value in bindings.items())


def find_service_account(payload: dict[str, Any]) -> str:
    values: list[str] = []

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
        elif isinstance(value, str):
            values.append(value)

    collect(payload)
    for value in values:
        match = ACCOUNT_PATTERN.search(value)
        if match:
            return match.group(0)
    raise DeployError(
        "Could not find Cloud Build's service-account email in its response."
    )


def get_url(service_name: str, project_id: str, region: str) -> str:
    service = get_json(
        (
            "run",
            "services",
            "describe",
            service_name,
            f"--project={project_id}",
            f"--region={region}",
        )
    )
    url = str(service.get("status", {}).get("url", "")).strip()
    if not url.startswith("https://"):
        raise DeployError(f"Cloud Run did not return a URL for service {service_name}.")
    return url.rstrip("/")


def resolve_file_path(value: str) -> Path | None:
    if not value:
        return None
    candidate = Path(value).expanduser()
    if candidate.is_absolute() and candidate.is_file():
        return candidate.resolve()
    for root in (ROOT, BACKEND):
        resolved = (root / candidate).resolve()
        if resolved.is_file():
            return resolved
    return None


def configure_apis(project_id: str) -> None:
    print("Enabling required Google Cloud APIs...")
    gcloud(
        "services",
        "enable",
        *REQUIRED_APIS,
        f"--project={project_id}",
        "--quiet",
    )


def configure_artifact_registry(
    project_id: str,
    project_number: str,
    region: str,
    repository: str,
) -> str:
    result = run(
        [
            "gcloud",
            "artifacts",
            "repositories",
            "describe",
            repository,
            f"--location={region}",
            f"--project={project_id}",
        ],
        capture_output=True,
        allow_failure=True,
    )
    if result.returncode:
        gcloud(
            "artifacts",
            "repositories",
            "create",
            repository,
            "--repository-format=docker",
            f"--location={region}",
            "--description=JobPilot Cloud Run images",
            f"--project={project_id}",
            "--quiet",
        )

    build_identity = get_json(
        ("builds", "get-default-service-account", f"--project={project_id}")
    )
    build_service_account = find_service_account(build_identity)
    gcloud(
        "artifacts",
        "repositories",
        "add-iam-policy-binding",
        repository,
        f"--location={region}",
        f"--project={project_id}",
        f"--member=serviceAccount:{build_service_account}",
        "--role=roles/artifactregistry.writer",
        "--condition=None",
        "--quiet",
    )
    return f"{region}-docker.pkg.dev/{project_id}/{repository}"


def build_backend(project_id: str, image: str) -> None:
    print(f"Building backend image {image}...")
    gcloud(
        "builds",
        "submit",
        f"--tag={image}",
        str(BACKEND),
        f"--project={project_id}",
    )


def build_frontend(project_id: str, image: str, api_base_url: str) -> None:
    cloudbuild_config = "\n".join(
        (
            "steps:",
            "  - name: gcr.io/cloud-builders/docker",
            "    args: "
            + json.dumps(
                [
                    "build",
                    "--build-arg",
                    f"VITE_API_BASE_URL={api_base_url}",
                    "--tag",
                    image,
                    ".",
                ]
            ),
            "images: " + json.dumps([image]),
            "",
        )
    )
    with tempfile.TemporaryDirectory(prefix="jobpilot-cloudbuild-") as temp_dir:
        config_path = Path(temp_dir) / "cloudbuild.yaml"
        config_path.write_text(cloudbuild_config, encoding="utf-8")
        print(f"Building frontend image {image}...")
        gcloud(
            "builds",
            "submit",
            str(FRONTEND),
            f"--config={config_path}",
            f"--project={project_id}",
        )


def build_secrets_txt_content(config: dict[str, str], api_key: str) -> str:
    """Consolidate all dotenv secrets/config into one secrets.txt payload for GCP Secret Manager."""
    openrouter_key = config.get("OPENROUTER_API_KEY", "").strip()
    openai_key = config.get("OPENAI_API_KEY", "").strip()
    if not openrouter_key and openai_key.startswith("sk-or-"):
        openrouter_key = openai_key

    ordered_keys: list[tuple[str, str]] = [
        ("API_KEY", api_key),
        ("DASHBOARD_PASSCODE", config.get("DASHBOARD_PASSCODE", "").strip()),
        ("DATABASE_URL", config.get("DATABASE_URL", "sqlite:///./data/jobpilot.db").strip()),
        ("LLM_PROVIDER", config.get("LLM_PROVIDER", "auto").strip() or "auto"),
        ("GEMINI_API_KEY", config.get("GEMINI_API_KEY", "").strip()),
        ("GEMINI_MODEL", config.get("GEMINI_MODEL", "").strip()),
        ("OPENROUTER_API_KEY", openrouter_key),
        ("OPENROUTER_MODEL", config.get("OPENROUTER_MODEL", "").strip()),
        ("OPENROUTER_BASE_URL", config.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").strip()),
        ("SEARCH_PROVIDER", config.get("SEARCH_PROVIDER", "").strip()),
        ("SEARCH_API_KEY", config.get("SEARCH_API_KEY", "").strip()),
        ("GOOGLE_CSE_CX", config.get("GOOGLE_CSE_CX", "").strip()),
        ("MAIL_PROVIDER", config.get("MAIL_PROVIDER", "gmail").strip() or "gmail"),
        ("SMTP_HOST", config.get("SMTP_HOST", "").strip()),
        ("SMTP_PORT", (config.get("SMTP_PORT", "587") or "587").strip()),
        ("SMTP_USER", config.get("SMTP_USER", "").strip()),
        ("SMTP_PASS", config.get("SMTP_PASS", "").strip()),
        ("MAIL_USERNAME", config.get("MAIL_USERNAME", "").strip()),
        ("MAIL_PASSWORD", config.get("MAIL_PASSWORD", "").strip()),
        ("MAIL_FROM", config.get("MAIL_FROM", "").strip()),
        ("MAIL_SERVER", config.get("MAIL_SERVER", "").strip()),
        ("SEND_MODE", config.get("SEND_MODE", "DRAFT_ONLY").strip() or "DRAFT_ONLY"),
        ("SCHEDULE_CRON", config.get("SCHEDULE_CRON", "0 7 * * *").strip() or "0 7 * * *"),
        ("MAX_JOBS_PER_RUN", (config.get("MAX_JOBS_PER_RUN", "15") or "15").strip()),
        ("MAX_EMAILS_PER_DAY", (config.get("MAX_EMAILS_PER_DAY", "10") or "10").strip()),
    ]
    lines = [f"{k}={v}" for k, v in ordered_keys if v != ""]
    return "\n".join(lines) + "\n"


def write_secrets_txt_file(config: dict[str, str], api_key: str) -> Path:
    """Write consolidated secrets.txt locally (git/docker ignored) with safe permissions."""
    secrets_path = ROOT / "secrets.txt"
    content = build_secrets_txt_content(config, api_key)
    secrets_path.write_text(content, encoding="utf-8")
    if os.name != "nt":
        secrets_path.chmod(0o600)
    return secrets_path


def configured_secret_values(
    config: dict[str, str], api_key: str
) -> tuple[dict[str, str], dict[str, str]]:
    env_secrets: dict[str, str] = {}
    env_bundle_secret = secret_name(config, "ENV_SECRETS", "jobpilot-env-secrets")
    file_secrets: dict[str, str] = {"/app/env/secrets.txt": env_bundle_secret}

    token_file = resolve_file_path(config.get("GMAIL_TOKEN_FILE", "").strip())
    mail_provider = config.get("MAIL_PROVIDER", "gmail").strip().lower()
    if mail_provider == "gmail" and token_file is None:
        raise DeployError(
            "MAIL_PROVIDER=gmail but GMAIL_TOKEN_FILE is missing. Run "
            "`python scripts/authorize_gmail.py`, then set GMAIL_TOKEN_FILE in .env."
        )
    if token_file is not None:
        token_name = (
            config.get("GMAIL_TOKEN_SECRET", "").strip() or "jobpilot-gmail-token"
        )
        file_secrets["/app/secrets/gmail_token.json"] = token_name

    return env_secrets, file_secrets


def publish_secrets(
    project_id: str,
    runtime_service_account: str,
    api_key: str,
    config: dict[str, str],
    env_secrets: dict[str, str],
    file_secrets: dict[str, str],
) -> None:
    secrets_path = write_secrets_txt_file(config, api_key)
    env_bundle_secret = file_secrets["/app/env/secrets.txt"]
    ensure_secret(env_bundle_secret, secrets_path.read_bytes(), project_id)

    token_file = resolve_file_path(config.get("GMAIL_TOKEN_FILE", "").strip())
    if token_file is not None and "/app/secrets/gmail_token.json" in file_secrets:
        ensure_secret(
            file_secrets["/app/secrets/gmail_token.json"],
            token_file.read_bytes(),
            project_id,
        )

    secret_ids = set(env_secrets.values()) | set(file_secrets.values())
    for secret_id in sorted(secret_ids):
        add_secret_binding(
            project_id,
            secret_id,
            f"serviceAccount:{runtime_service_account}",
        )


def ensure_state_bucket_and_seed_resume(
    project_id: str,
    region: str,
    runtime_service_account: str,
    config: dict[str, str],
) -> str:
    """Create a private GCS bucket for Master Resume persistence across Cloud Run cold starts."""
    bucket_name = (
        config.get("GCS_STATE_BUCKET", "").strip()
        or f"{project_id}-jobpilot-state"
    )
    bucket_uri = f"gs://{bucket_name}"
    describe = run(
        ["gcloud", "storage", "buckets", "describe", bucket_uri, f"--project={project_id}"],
        capture_output=True,
        allow_failure=True,
    )
    if describe.returncode:
        gcloud(
            "storage",
            "buckets",
            "create",
            bucket_uri,
            f"--location={region}",
            "--uniform-bucket-level-access",
            "--public-access-prevention",
            f"--project={project_id}",
            "--quiet",
        )
    gcloud(
        "storage",
        "buckets",
        "add-iam-policy-binding",
        bucket_uri,
        f"--member=serviceAccount:{runtime_service_account}",
        "--role=roles/storage.objectAdmin",
        f"--project={project_id}",
        "--quiet",
    )

    master_dir = BACKEND / "data" / "Applications" / "Master"
    resumes = sorted(
        (
            p
            for p in master_dir.glob("Base_Resume_*")
            if p.is_file() and p.suffix.lower() in {".pdf", ".docx", ".txt", ".md"}
        ),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if resumes:
        latest_resume = resumes[0]
        print(f"Syncing local Master Resume ({latest_resume.name}) to private {bucket_uri}...")
        gcloud(
            "storage",
            "cp",
            str(latest_resume),
            f"{bucket_uri}/master_resume/latest.bin",
            f"--project={project_id}",
            "--quiet",
        )
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=False
        ) as tmp:
            json.dump({"filename": latest_resume.name}, tmp)
            meta_tmp = Path(tmp.name)
        try:
            gcloud(
                "storage",
                "cp",
                str(meta_tmp),
                f"{bucket_uri}/master_resume/latest.json",
                f"--project={project_id}",
                "--quiet",
            )
        finally:
            meta_tmp.unlink(missing_ok=True)
    return bucket_name


def base_environment(
    config: dict[str, str],
    project_id: str,
    project_number: str,
    region: str,
    job_name: str,
    scheduler_name: str,
    frontend_origin: str,
    state_bucket: str = "",
) -> dict[str, str]:
    environment = {
        "APP_ENV": "production",
        "LOG_LEVEL": config.get("LOG_LEVEL", "INFO"),
        "GCP_PROJECT_ID": project_id,
        "GCP_PROJECT_NUMBER": project_number,
        "GCP_REGION": region,
        "GCP_RUN_JOB_NAME": job_name,
        "GCP_SCHEDULER_JOB_NAME": scheduler_name,
        "GCP_ENV_SECRET_NAME": secret_name(config, "ENV_SECRETS", "jobpilot-env-secrets"),
        "GCS_STATE_BUCKET": state_bucket,
        "ENV_SECRETS_FILE": "/app/env/secrets.txt",
        "GMAIL_TOKEN_FILE": "/app/secrets/gmail_token.json",
        "FRONTEND_ORIGIN": frontend_origin,
        "TZ": config.get("TZ", "Asia/Kolkata"),
        "DATA_DIR": "/tmp/jobpilot-data",
        "LLM_PROVIDER": config.get("LLM_PROVIDER", "auto"),
        "GEMINI_MODEL": config.get("GEMINI_MODEL", ""),
        "OPENROUTER_MODEL": config.get("OPENROUTER_MODEL", ""),
        "OPENROUTER_BASE_URL": config.get(
            "OPENROUTER_BASE_URL",
            "https://openrouter.ai/api/v1",
        ),
        "SEARCH_PROVIDER": config.get("SEARCH_PROVIDER", ""),
        "GOOGLE_CSE_CX": config.get("GOOGLE_CSE_CX", ""),
        "MAIL_PROVIDER": config.get("MAIL_PROVIDER", "gmail"),
        "SMTP_HOST": config.get("SMTP_HOST", ""),
        "SMTP_PORT": config.get("SMTP_PORT", "587") or "587",
        "SMTP_USER": config.get("SMTP_USER", ""),
        "MAIL_USERNAME": config.get("MAIL_USERNAME", ""),
        "MAIL_FROM": config.get("MAIL_FROM", ""),
        "MAIL_SERVER": config.get("MAIL_SERVER", ""),
        "SEND_MODE": config.get("SEND_MODE", "DRAFT_ONLY"),
        "SCHEDULE_CRON": config.get("SCHEDULE_CRON", "0 7 * * *"),
        "MAX_JOBS_PER_RUN": config.get("MAX_JOBS_PER_RUN", "15") or "15",
        "MAX_EMAILS_PER_DAY": config.get("MAX_EMAILS_PER_DAY", "10") or "10",
    }
    return environment


def cloud_run_secret_bindings(
    env_secrets: dict[str, str],
    file_secrets: dict[str, str],
) -> str:
    bindings = {variable: f"{name}:latest" for variable, name in env_secrets.items()}
    bindings.update({path: f"{name}:latest" for path, name in file_secrets.items()})
    return ",".join(f"{key}={value}" for key, value in bindings.items())


def deploy_backend_service(
    project_id: str,
    region: str,
    service_name: str,
    image: str,
    runtime_service_account: str,
    environment: dict[str, str],
    secret_bindings: str,
    *,
    max_instances: int = 3,
) -> None:
    print(f"Deploying backend API Cloud Run service {service_name}...")
    gcloud(
        "run",
        "deploy",
        service_name,
        f"--image={image}",
        f"--region={region}",
        f"--project={project_id}",
        "--platform=managed",
        "--allow-unauthenticated",
        "--port=8000",
        "--memory=2Gi",
        "--cpu=1",
        "--timeout=3600",
        f"--max-instances={max_instances}",
        f"--service-account={runtime_service_account}",
        f"--set-env-vars={env_flag(environment)}",
        f"--set-secrets={secret_bindings}",
        "--quiet",
    )


def deploy_frontend_service(
    project_id: str,
    region: str,
    service_name: str,
    image: str,
) -> None:
    print(f"Deploying frontend Cloud Run service {service_name}...")
    gcloud(
        "run",
        "deploy",
        service_name,
        f"--image={image}",
        f"--region={region}",
        f"--project={project_id}",
        "--platform=managed",
        "--allow-unauthenticated",
        "--port=80",
        "--memory=512Mi",
        "--cpu=1",
        "--max-instances=3",
        "--quiet",
    )


def deploy_run_job(
    project_id: str,
    region: str,
    job_name: str,
    image: str,
    runtime_service_account: str,
    environment: dict[str, str],
    secret_bindings: str,
) -> None:
    print(f"Deploying scheduled Cloud Run Job {job_name}...")
    gcloud(
        "run",
        "jobs",
        "deploy",
        job_name,
        f"--image={image}",
        f"--region={region}",
        f"--project={project_id}",
        "--memory=2Gi",
        "--cpu=1",
        "--max-retries=1",
        "--task-timeout=3600",
        f"--service-account={runtime_service_account}",
        "--command=python",
        "--args=-m,app.cli",
        f"--set-env-vars={env_flag(environment)}",
        f"--set-secrets={secret_bindings}",
        "--quiet",
    )


def grant_scheduler_permissions(
    project_id: str,
    project_number: str,
    runtime_service_account: str,
    scheduler_service_account: str,
) -> None:
    scheduler_agent = (
        f"service-{project_number}@gcp-sa-cloudscheduler.iam.gserviceaccount.com"
    )
    add_project_role(
        project_id,
        f"serviceAccount:{runtime_service_account}",
        "roles/cloudscheduler.admin",
    )
    add_service_account_role(
        project_id,
        scheduler_service_account,
        f"serviceAccount:{runtime_service_account}",
        "roles/iam.serviceAccountUser",
    )
    add_service_account_role(
        project_id,
        scheduler_service_account,
        f"serviceAccount:{scheduler_agent}",
        "roles/iam.serviceAccountTokenCreator",
    )


def bind_job_invoker(
    project_id: str,
    region: str,
    job_name: str,
    scheduler_service_account: str,
) -> None:
    gcloud(
        "run",
        "jobs",
        "add-iam-policy-binding",
        job_name,
        f"--region={region}",
        f"--project={project_id}",
        f"--member=serviceAccount:{scheduler_service_account}",
        "--role=roles/run.invoker",
        "--quiet",
    )


def configure_scheduler(
    project_id: str,
    region: str,
    job_name: str,
    scheduler_name: str,
    schedule: str,
    timezone: str,
    scheduler_service_account: str,
) -> None:
    result = run(
        [
            "gcloud",
            "scheduler",
            "jobs",
            "describe",
            scheduler_name,
            f"--location={region}",
            f"--project={project_id}",
            "--format=json",
        ],
        capture_output=True,
        allow_failure=True,
    )
    run_uri = (
        f"https://run.googleapis.com/v2/projects/{project_id}/locations/"
        f"{region}/jobs/{job_name}:run"
    )
    if result.returncode:
        # Scheduler's state is output-only on create, and gcloud has no
        # --paused create flag. This syntactically valid impossible date cannot
        # trigger while the job is created and immediately paused.
        print("Creating Cloud Scheduler job in a safe state before pausing it...")
        gcloud(
            "scheduler",
            "jobs",
            "create",
            "http",
            scheduler_name,
            f"--location={region}",
            f"--schedule={PENDING_SCHEDULER_CRON}",
            f"--time-zone={timezone}",
            f"--uri={run_uri}",
            "--http-method=POST",
            f"--oauth-service-account-email={scheduler_service_account}",
            f"--description={PENDING_SCHEDULER_DESCRIPTION}",
            f"--project={project_id}",
            "--quiet",
        )
        gcloud(
            "scheduler",
            "jobs",
            "pause",
            scheduler_name,
            f"--location={region}",
            f"--project={project_id}",
            "--quiet",
        )
        gcloud(
            "scheduler",
            "jobs",
            "update",
            "http",
            scheduler_name,
            f"--location={region}",
            f"--schedule={schedule}",
            f"--time-zone={timezone}",
            f"--uri={run_uri}",
            "--http-method=POST",
            f"--oauth-service-account-email={scheduler_service_account}",
            f"--description={ACTIVE_SCHEDULER_DESCRIPTION}",
            f"--project={project_id}",
            "--quiet",
        )
        return

    try:
        existing_job = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except (AttributeError, json.JSONDecodeError) as exc:
        raise DeployError(
            "Could not inspect the existing Cloud Scheduler job."
        ) from exc

    if existing_job.get("description") == PENDING_SCHEDULER_DESCRIPTION:
        print(
            "Finishing an interrupted Scheduler setup; pausing before applying its schedule..."
        )
        if existing_job.get("state") != "PAUSED":
            gcloud(
                "scheduler",
                "jobs",
                "pause",
                scheduler_name,
                f"--location={region}",
                f"--project={project_id}",
                "--quiet",
            )
        gcloud(
            "scheduler",
            "jobs",
            "update",
            "http",
            scheduler_name,
            f"--location={region}",
            f"--schedule={schedule}",
            f"--time-zone={timezone}",
            f"--uri={run_uri}",
            "--http-method=POST",
            f"--oauth-service-account-email={scheduler_service_account}",
            f"--description={ACTIVE_SCHEDULER_DESCRIPTION}",
            f"--project={project_id}",
            "--quiet",
        )
        return

    print("Updating Cloud Scheduler job without changing its current state...")
    gcloud(
        "scheduler",
        "jobs",
        "update",
        "http",
        scheduler_name,
        f"--location={region}",
        f"--schedule={schedule}",
        f"--time-zone={timezone}",
        f"--uri={run_uri}",
        "--http-method=POST",
        f"--oauth-service-account-email={scheduler_service_account}",
        f"--project={project_id}",
        "--quiet",
    )


def register_cloud_deploy(
    project_id: str,
    region: str,
    pipeline_name: str,
    target_name: str,
    deploy_service_account: str,
) -> None:
    config_text = f"""apiVersion: deploy.cloud.google.com/v1
kind: DeliveryPipeline
metadata:
  name: {pipeline_name}
description: JobPilot Cloud Run delivery pipeline
serialPipeline:
  stages:
    - targetId: {target_name}
---
apiVersion: deploy.cloud.google.com/v1
kind: Target
metadata:
  name: {target_name}
description: JobPilot Cloud Run production target
executionConfigs:
  - usages:
      - RENDER
      - DEPLOY
    serviceAccount: {deploy_service_account}
run:
  location: projects/{project_id}/locations/{region}
"""
    with tempfile.TemporaryDirectory(prefix="jobpilot-deploy-") as temp_dir:
        config_path = Path(temp_dir) / "clouddeploy.yaml"
        config_path.write_text(config_text, encoding="utf-8")
        print("Registering Cloud Deploy pipeline and target...")
        gcloud(
            "deploy",
            "apply",
            f"--file={config_path}",
            f"--region={region}",
            f"--project={project_id}",
            "--quiet",
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Deploy JobPilot's frontend, API, Cloud Run Job, and Scheduler."
    )
    parser.add_argument(
        "--project", help="GCP project ID; defaults to .env or gcloud config."
    )
    parser.add_argument(
        "--region", help="GCP region; defaults to GCP_REGION or asia-south1."
    )
    parser.add_argument(
        "--check", action="store_true", help="Run preflight checks only."
    )
    parser.add_argument(
        "--generate-api-key",
        action="store_true",
        help="Generate a strong API_KEY and save it into root .env and existing backend/.env.",
    )
    parser.add_argument(
        "--allow-ephemeral-sqlite",
        action="store_true",
        help="Allow Cloud Run's temporary local SQLite storage for a demo deployment.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = load_config()
    project_id = choose_project(config, args.project)
    region = (
        args.region or config.get("REGION") or config.get("GCP_REGION") or "asia-south1"
    )

    if not PROJECT_ID_PATTERN.fullmatch(project_id):
        raise DeployError(f"Invalid GCP project ID: {project_id}")
    if (
        not (BACKEND / "Dockerfile").is_file()
        or not (FRONTEND / "Dockerfile").is_file()
    ):
        raise DeployError(
            "Expected backend/Dockerfile and frontend/Dockerfile in the repository."
        )
    if not (FRONTEND / "package.json").is_file():
        raise DeployError("frontend/package.json is missing.")

    api_key = validate_api_key(config, args.generate_api_key, args.check)
    active_account()
    project_number, resolved_project_id = ensure_project_access(project_id)
    project_id = resolved_project_id

    database_url = config.get("DATABASE_URL", "sqlite:///./data/jobpilot.db").strip()
    if database_url.startswith("sqlite"):
        message = (
            "DATABASE_URL uses SQLite. Cloud Run storage is ephemeral and separate service "
            "instances do not share files."
        )
        if not args.allow_ephemeral_sqlite:
            raise DeployError(
                f"{message} Set DATABASE_URL to a durable database, or pass "
                "--allow-ephemeral-sqlite for a non-persistent demo deployment."
            )
        print(f"WARNING: {message}", file=sys.stderr)

    mail_provider = config.get("MAIL_PROVIDER", "gmail").strip().lower()
    if mail_provider not in {"gmail", "imap", "outlook"}:
        raise DeployError("MAIL_PROVIDER must be gmail, imap, or outlook.")
    if mail_provider == "outlook":
        print(
            "WARNING: Outlook COM is unavailable in Cloud Run; use Gmail or SMTP for sending.",
            file=sys.stderr,
        )
    env_secrets, file_secrets = configured_secret_values(config, api_key)

    if args.check:
        print(
            f"Preflight passed for project {project_id} in {region}. "
            "No GCP resources were changed."
        )
        return 0

    repository = config.get("ARTIFACT_REPOSITORY", "jobpilot-repo")
    backend_service = config.get("BACKEND_SERVICE_NAME", "jobpilot-api")
    frontend_service = config.get("FRONTEND_SERVICE_NAME", "jobpilot-frontend")
    job_name = config.get("GCP_RUN_JOB_NAME", "jobpilot-search-agent")
    scheduler_name = config.get("GCP_SCHEDULER_JOB_NAME", "jobpilot-search-daily")
    pipeline_name = config.get("PIPELINE_NAME", "jobpilot-pipeline")
    target_name = config.get("TARGET_NAME", "prod-env")
    runtime_sa_name = config.get("RUNNER_SA_NAME", "jobpilot-runner")
    deploy_sa_name = config.get("DEPLOY_SA_NAME", "jobpilot-deploy-sa")
    schedule = config.get("SCHEDULE", config.get("SCHEDULE_CRON", "0 7 * * *"))
    timezone = config.get("TIMEZONE", config.get("TZ", "Asia/Kolkata"))
    image_tag = config.get("IMAGE_TAG", "").strip() or datetime.now(UTC).strftime(
        "%Y%m%d%H%M%S"
    )

    print(f"Target GCP project: {project_id}; region: {region}")
    print(
        "Cloud Run frontend and API will be publicly reachable; API routes require X-API-Key."
    )
    print("Deploying services and preparing Cloud Run resources...")
    configure_apis(project_id)
    artifact_root = configure_artifact_registry(
        project_id,
        project_number,
        region,
        repository,
    )

    runtime_sa = ensure_service_account(runtime_sa_name, project_id)
    deploy_sa = ensure_service_account(deploy_sa_name, project_id)
    scheduler_sa = f"{project_number}-compute@developer.gserviceaccount.com"
    scheduler_sa_result = run(
        [
            "gcloud",
            "iam",
            "service-accounts",
            "describe",
            scheduler_sa,
            f"--project={project_id}",
        ],
        capture_output=True,
        allow_failure=True,
    )
    if scheduler_sa_result.returncode:
        raise DeployError(
            "The default Compute Engine service account is unavailable. Enable Compute "
            "Engine API or restore the account before deploying."
        )

    deployer_account = active_account()
    deployer_member = (
        f"serviceAccount:{deployer_account}"
        if deployer_account.endswith(".gserviceaccount.com")
        else f"user:{deployer_account}"
    )
    add_service_account_role(
        project_id,
        runtime_sa,
        deployer_member,
        "roles/iam.serviceAccountUser",
    )
    add_service_account_role(
        project_id,
        deploy_sa,
        deployer_member,
        "roles/iam.serviceAccountUser",
    )
    add_service_account_role(
        project_id,
        scheduler_sa,
        deployer_member,
        "roles/iam.serviceAccountUser",
    )
    grant_scheduler_permissions(project_id, project_number, runtime_sa, scheduler_sa)
    add_project_role(
        project_id,
        f"serviceAccount:{deploy_sa}",
        "roles/clouddeploy.jobRunner",
    )
    add_project_role(
        project_id,
        f"serviceAccount:{deploy_sa}",
        "roles/run.developer",
    )
    add_service_account_role(
        project_id,
        runtime_sa,
        f"serviceAccount:{deploy_sa}",
        "roles/iam.serviceAccountUser",
    )

    publish_secrets(
        project_id,
        runtime_sa,
        api_key,
        config,
        env_secrets,
        file_secrets,
    )
    state_bucket = ensure_state_bucket_and_seed_resume(
        project_id,
        region,
        runtime_sa,
        config,
    )
    bindings = cloud_run_secret_bindings(env_secrets, file_secrets)
    image_suffix = f":{image_tag}"
    backend_image = f"{artifact_root}/backend{image_suffix}"
    frontend_image = f"{artifact_root}/frontend{image_suffix}"

    build_backend(project_id, backend_image)
    initial_environment = base_environment(
        config,
        project_id,
        project_number,
        region,
        job_name,
        scheduler_name,
        "http://localhost:5173",
        state_bucket,
    )
    is_sqlite = config.get("DATABASE_URL", "sqlite:///").strip().lower().startswith("sqlite")
    deploy_backend_service(
        project_id,
        region,
        backend_service,
        backend_image,
        runtime_sa,
        initial_environment,
        bindings,
        max_instances=1 if is_sqlite else 3,
    )
    backend_url = get_url(backend_service, project_id, region)

    build_frontend(project_id, frontend_image, f"{backend_url}/api/v1")
    deploy_frontend_service(project_id, region, frontend_service, frontend_image)
    frontend_url = get_url(frontend_service, project_id, region)

    gcloud(
        "run",
        "services",
        "update",
        backend_service,
        f"--region={region}",
        f"--project={project_id}",
        f"--update-env-vars={env_flag({'FRONTEND_ORIGIN': frontend_url})}",
        "--quiet",
    )

    job_environment = base_environment(
        config,
        project_id,
        project_number,
        region,
        job_name,
        scheduler_name,
        frontend_url,
        state_bucket,
    )
    deploy_run_job(
        project_id,
        region,
        job_name,
        backend_image,
        runtime_sa,
        job_environment,
        bindings,
    )
    bind_job_invoker(project_id, region, job_name, scheduler_sa)
    configure_scheduler(
        project_id,
        region,
        job_name,
        scheduler_name,
        schedule,
        timezone,
        scheduler_sa,
    )
    register_cloud_deploy(
        project_id,
        region,
        pipeline_name,
        target_name,
        deploy_sa,
    )

    print("\nDeployment completed.")
    print(f"Frontend: {frontend_url}")
    print(f"Backend API: {backend_url}")
    print(f"Cloud Run Job: {job_name}")
    print(f"Cloud Scheduler: {scheduler_name} ({schedule}, {timezone})")
    print("A newly created Scheduler job remains paused until Dashboard approval.")
    print(
        "Open the frontend and enter the API_KEY from your local .env in the API Key dialog."
    )
    print("No Cloud Run Job execution was started by this deployment.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DeployError as exc:
        print(f"Deployment stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
