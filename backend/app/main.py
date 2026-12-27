"""FastAPI application factory, CORS, exception handlers, and routers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.applications import router as applications_router
from app.api.auth import router as auth_router
from app.api.automation import router as automation_router
from app.api.deploy import router as deploy_router
from app.api.email_accounts import router as email_accounts_router
from app.api.emails import emails_router, files_router, replies_router
from app.api.freelance import router as freelance_router
from app.api.health import router as health_router
from app.api.insights import router as insights_router
from app.api.jobs import router as jobs_router
from app.api.learning import router as learning_router
from app.api.resumes import router as resumes_router
from app.api.runs import router as runs_router
from app.api.settings import router as settings_router
from app.api.stats import exports_router, stats_router
from app.api.trainer import router as trainer_router
from app.api.trainer_advanced import router as trainer_advanced_router
from app.config import Settings, get_settings
from app.db import create_db_engine, create_session_factory
from app.schemas.common import ErrorResponse
from app.utils.logging import configure_logging

logger = logging.getLogger(__name__)


def _register_exception_handlers(app: FastAPI) -> None:
    """Ensure all errors follow the {code, message, details} response shape."""

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and {"code", "message"}.issubset(exc.detail.keys()):
            payload = ErrorResponse(
                code=str(exc.detail["code"]),
                message=str(exc.detail["message"]),
                details=exc.detail.get("details"),
            )
        else:
            payload = ErrorResponse(
                code=f"HTTP_{exc.status_code}",
                message=str(exc.detail),
                details=None,
            )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            details=exc.errors(),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=payload.model_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", type(exc).__name__)
        payload = ErrorResponse(
            code="INTERNAL_ERROR",
            message="An internal server error occurred.",
            details=None,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(
        log_level=resolved_settings.log_level,
        log_dir=resolved_settings.logs_dir,
    )

    engine = create_db_engine(resolved_settings.database_url)
    session_factory = create_session_factory(engine)

    application = FastAPI(
        title="JobPilot API",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.state.settings = resolved_settings
    application.state.engine = engine
    application.state.session_factory = session_factory

    if resolved_settings.app_env != "test":
        from pathlib import Path
        from alembic import command
        from alembic.config import Config

        backend_root = Path(__file__).resolve().parents[1]
        alembic_ini = backend_root / "alembic.ini"
        if alembic_ini.exists():
            cfg = Config(str(alembic_ini))
            cfg.set_main_option("script_location", str(backend_root / "alembic"))
            cfg.set_main_option("sqlalchemy.url", resolved_settings.database_url)
            command.upgrade(cfg, "head")

        # Release any orphaned lock left by a crashed/restarted server process
        from app.models import Run, RunLock
        from app.utils.time_ist import utc_now_iso

        with session_factory() as db:
            lock = db.get(RunLock, 1)
            if lock is not None and lock.is_locked:
                if lock.run_id is not None:
                    holder = db.get(Run, lock.run_id)
                    if holder is not None and holder.status == "RUNNING":
                        holder.status = "FAILED"
                        holder.finished_at = utc_now_iso()
                        holder.errors_json = list(holder.errors_json or []) + [
                            "Server restarted while run was in progress; lock released."
                        ]
                lock.is_locked = False
                lock.run_id = None
                lock.acquired_at = None
                db.commit()

            from app.services.gcs_state import (
                bootstrap_gmail_token_from_gcs,
                bootstrap_master_resume_from_gcs,
            )

            bootstrap_master_resume_from_gcs(db, resolved_settings)
            bootstrap_gmail_token_from_gcs(resolved_settings)

    cors_origins = [
        origin.strip()
        for origin in resolved_settings.frontend_origin.split(",")
        if origin.strip()
    ]
    if resolved_settings.app_env == "development" and "http://127.0.0.1:5173" not in cors_origins:
        cors_origins.append("http://127.0.0.1:5173")

    cors_origin_regex: str | None = None
    if resolved_settings.app_env == "production" or any(
        ".run.app" in origin for origin in cors_origins
    ):
        cors_origin_regex = (
            r"^https://jobpilot-frontend-[a-z0-9-]+\.(?:[a-z0-9-]+\.)?run\.app$"
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    _register_exception_handlers(application)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(resumes_router, prefix="/api/v1")
    application.include_router(jobs_router, prefix="/api/v1")
    application.include_router(applications_router, prefix="/api/v1")
    application.include_router(emails_router, prefix="/api/v1")
    application.include_router(email_accounts_router, prefix="/api/v1")
    application.include_router(replies_router, prefix="/api/v1")
    application.include_router(files_router, prefix="/api/v1")
    application.include_router(runs_router, prefix="/api/v1")
    application.include_router(settings_router, prefix="/api/v1")
    application.include_router(stats_router, prefix="/api/v1")
    application.include_router(exports_router, prefix="/api/v1")
    application.include_router(insights_router, prefix="/api/v1")
    application.include_router(learning_router, prefix="/api/v1")
    application.include_router(freelance_router, prefix="/api/v1")
    application.include_router(trainer_router, prefix="/api/v1")
    application.include_router(trainer_advanced_router, prefix="/api/v1")
    application.include_router(deploy_router, prefix="/api/v1")
    application.include_router(automation_router, prefix="/api/v1")

    return application


def _default_app() -> FastAPI:
    """Instantiate default ASGI app for uvicorn `app.main:app`."""
    return create_app()


def __getattr__(name: str) -> Any:
    """Lazily create `app` on attribute access so imports in unit tests stay isolated."""
    if name == "app":
        return _default_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
