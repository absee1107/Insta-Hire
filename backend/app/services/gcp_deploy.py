"""Task 28: Google Cloud Deploy REST API client & configuration helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

CLOUDDEPLOY_BASE_URL = "https://clouddeploy.googleapis.com/v1"
REQUIRED_GCP_APIS = (
    "clouddeploy.googleapis.com",
    "cloudbuild.googleapis.com",
    "run.googleapis.com",
    "container.googleapis.com",
    "artifactregistry.googleapis.com",
)
REQUIRED_EXECUTION_ROLES = (
    "roles/clouddeploy.jobRunner",
    "roles/iam.serviceAccountUser",
    "roles/run.developer",
)


@dataclass(frozen=True)
class CloudDeployConfig:
    project_id: str
    project_number: str
    region: str = "us-central1"
    pipeline_id: str = "jobpilot-pipeline"
    execution_sa: str = ""

    @property
    def resolved_sa(self) -> str:
        return self.execution_sa or f"jobpilot-deploy-sa@{self.project_id}.iam.gserviceaccount.com"

    @property
    def parent(self) -> str:
        return f"projects/{self.project_id}/locations/{self.region}"

    def build_delivery_pipeline_payload(self) -> dict[str, Any]:
        return {
            "description": "JobPilot delivery pipeline to Cloud Run (dev-env -> prod-env)",
            "serialPipeline": {
                "stages": [
                    {"targetId": "dev-env", "profiles": []},
                    {"targetId": "prod-env", "profiles": []},
                ]
            },
        }

    def build_release_payload(self, image_uri: str, description: str = "Automated JobPilot release") -> dict[str, Any]:
        return {
            "description": description,
            "buildArtifacts": [
                {
                    "image": "jobpilot-backend",
                    "tag": image_uri,
                }
            ],
            "skaffoldConfigPath": "deploy/skaffold.yaml",
        }


def _resolve_access_token() -> str | None:
    """Resolve OAuth access token via Application Default Credentials without failing offline."""
    try:
        import google.auth
        from google.auth.transport.requests import Request as GoogleAuthRequest

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if creds and not creds.valid:
            creds.refresh(GoogleAuthRequest())
        return str(creds.token) if creds and creds.token else None
    except Exception:
        return None


def create_delivery_pipeline_via_rest(
    cfg: CloudDeployConfig,
    *,
    validate_only: bool = False,
    request_id: str | None = None,
    access_token: str | None = None,
) -> dict[str, Any]:
    """Call POST https://clouddeploy.googleapis.com/v1/{parent}/deliveryPipelines."""
    url = f"{CLOUDDEPLOY_BASE_URL}/{cfg.parent}/deliveryPipelines"
    params: dict[str, Any] = {"deliveryPipelineId": cfg.pipeline_id}
    if validate_only:
        params["validateOnly"] = "true"
    if request_id:
        params["requestId"] = request_id
    payload = cfg.build_delivery_pipeline_payload()

    token = access_token or _resolve_access_token()
    if not token:
        return {
            "dispatched": False,
            "endpoint": url,
            "params": params,
            "payload": payload,
            "error": "No GCP Application Default Credentials active; generated REST request payload.",
        }

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            url,
            params=params,
            json=payload,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
    if resp.status_code >= 400:
        return {
            "dispatched": False,
            "status_code": resp.status_code,
            "endpoint": url,
            "params": params,
            "payload": payload,
            "error": resp.text[:400],
        }
    return {"dispatched": True, "status_code": resp.status_code, "endpoint": url, "response": resp.json()}


def create_release_via_rest(
    cfg: CloudDeployConfig,
    *,
    release_id: str,
    image_uri: str,
    validate_only: bool = False,
    access_token: str | None = None,
) -> dict[str, Any]:
    """Call POST https://clouddeploy.googleapis.com/v1/{parent}/deliveryPipelines/{pipelineId}/releases."""
    url = f"{CLOUDDEPLOY_BASE_URL}/{cfg.parent}/deliveryPipelines/{cfg.pipeline_id}/releases"
    params: dict[str, Any] = {"releaseId": release_id}
    if validate_only:
        params["validateOnly"] = "true"
    payload = cfg.build_release_payload(image_uri=image_uri)

    token = access_token or _resolve_access_token()
    if not token:
        return {
            "dispatched": False,
            "endpoint": url,
            "params": params,
            "payload": payload,
            "error": "No GCP Application Default Credentials active; generated REST release payload.",
        }

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            url,
            params=params,
            json=payload,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
    if resp.status_code >= 400:
        return {
            "dispatched": False,
            "status_code": resp.status_code,
            "endpoint": url,
            "params": params,
            "payload": payload,
            "error": resp.text[:400],
        }
    return {"dispatched": True, "status_code": resp.status_code, "endpoint": url, "response": resp.json()}
