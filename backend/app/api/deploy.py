"""Task 28: GCP Cloud Deploy REST API & configuration inspection endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_app_settings, verify_api_key
from app.config import Settings
from app.services.gcp_deploy import (
    CLOUDDEPLOY_BASE_URL,
    REQUIRED_EXECUTION_ROLES,
    REQUIRED_GCP_APIS,
    CloudDeployConfig,
    create_delivery_pipeline_via_rest,
    create_release_via_rest,
)

router = APIRouter(
    prefix="/deploy",
    tags=["deploy"],
    dependencies=[Depends(verify_api_key)],
)


class DeployPipelineRequest(BaseModel):
    pipeline_id: str = "jobpilot-pipeline"
    validate_only: bool = True
    request_id: str | None = None


class DeployReleaseRequest(BaseModel):
    pipeline_id: str = "jobpilot-pipeline"
    release_id: str
    image_uri: str
    validate_only: bool = True


@router.get("/gcp-config", summary="Inspect GCP Cloud Deploy project, APIs, IAM roles & REST endpoints")
def get_gcp_deploy_config(settings: Settings = Depends(get_app_settings)) -> dict[str, object]:
    cfg = CloudDeployConfig(
        project_id=settings.gcp_project_id,
        project_number=settings.gcp_project_number,
        region=settings.gcp_region,
    )
    return {
        "project_id": cfg.project_id,
        "project_number": cfg.project_number,
        "region": cfg.region,
        "pipeline_id": cfg.pipeline_id,
        "execution_service_account": cfg.resolved_sa,
        "default_compute_sa": f"{cfg.project_number}-compute@developer.gserviceaccount.com",
        "required_apis": list(REQUIRED_GCP_APIS),
        "required_roles": list(REQUIRED_EXECUTION_ROLES),
        "endpoints": {
            "clouddeploy_base": CLOUDDEPLOY_BASE_URL,
            "create_pipeline": f"{CLOUDDEPLOY_BASE_URL}/{cfg.parent}/deliveryPipelines?deliveryPipelineId={cfg.pipeline_id}",
            "create_release": f"{CLOUDDEPLOY_BASE_URL}/{cfg.parent}/deliveryPipelines/{cfg.pipeline_id}/releases",
        },
    }


@router.post("/pipelines", summary="Register or validate Cloud Deploy DeliveryPipeline via REST API")
def deploy_create_pipeline(
    payload: DeployPipelineRequest,
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    cfg = CloudDeployConfig(
        project_id=settings.gcp_project_id,
        project_number=settings.gcp_project_number,
        region=settings.gcp_region,
        pipeline_id=payload.pipeline_id,
    )
    return create_delivery_pipeline_via_rest(
        cfg,
        validate_only=payload.validate_only,
        request_id=payload.request_id,
    )


@router.post("/releases", summary="Create or validate a Cloud Deploy Release via REST API")
def deploy_create_release(
    payload: DeployReleaseRequest,
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    cfg = CloudDeployConfig(
        project_id=settings.gcp_project_id,
        project_number=settings.gcp_project_number,
        region=settings.gcp_region,
        pipeline_id=payload.pipeline_id,
    )
    return create_release_via_rest(
        cfg,
        release_id=payload.release_id,
        image_uri=payload.image_uri,
        validate_only=payload.validate_only,
    )
