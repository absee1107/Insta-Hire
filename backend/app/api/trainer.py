"""Task 33: AI Interview Trainer, Teacher Mode, Practice Upload & Document Reviewer API."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import Job, PracticeReview, TrainingContent, UploadedPractice
from app.services.llm_client import build_llm_client
from app.services.trainer_service import (
    OPTIMUM_USAGE_GUIDE,
    build_teacher_module,
    evaluate_practice_or_document,
    parse_uploaded_practice_file,
    write_review_docx,
    write_training_docx_packs,
)
from app.utils.paths import resolve_under_base
from app.utils.time_ist import utc_now_iso

router = APIRouter(
    prefix="/training",
    tags=["training"],
    dependencies=[Depends(verify_api_key)],
)


class TeachRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=200)
    role: str = Field(default="GenAI Solution Architect / Delivery Manager", max_length=200)
    skill_level: str = Field(default="intermediate", max_length=64)
    job_id: int | None = None
    check_urls: bool = False


def _serialize_training(row: TrainingContent) -> dict[str, Any]:
    return {
        "id": row.id,
        "topic": row.topic,
        "role": row.role,
        "skill_level": row.skill_level,
        "job_id": row.job_id,
        "syllabus_path": row.syllabus_path,
        "practice_path": row.practice_path,
        "resources": row.resources_json,
        "content": row.content_json,
        "ts": row.ts,
    }


def _serialize_review(rev: PracticeReview, upload: UploadedPractice | None) -> dict[str, Any]:
    return {
        "id": rev.id,
        "upload_id": rev.upload_id,
        "file_name": upload.file_name if upload else "",
        "file_type": upload.file_type if upload else "",
        "topic": upload.topic if upload else "",
        "job_id": rev.job_id,
        "review_type": rev.review_type,
        "score": rev.score,
        "status": rev.status,
        "findings": rev.findings_json,
        "docx_path": rev.docx_path,
        "ts": rev.ts,
    }


@router.get("/guide", summary="Best optimum way to use the AI Agent guide")
def get_usage_guide() -> dict[str, Any]:
    return {
        "title": "Best Optimum Way to Use JobPilot",
        "phases": OPTIMUM_USAGE_GUIDE,
        "rules": [
            "Never rely on auto-send; always inspect recipient and attachments manually.",
            "Use AI Trainer before applying to any role scoring below 85.",
            "Never fabricate job experience — ground STAR stories in verified Facts Ledger bullets.",
        ],
    }


@router.get("/syllabus", summary="List generated Teacher Mode syllabus and practice packs")
def list_training_packs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(TrainingContent).order_by(TrainingContent.id.desc()).limit(50)).scalars().all()
    return [_serialize_training(r) for r in rows]


@router.post("/teach", status_code=status.HTTP_201_CREATED, summary="Generate Teacher Mode syllabus and DOCX packs")
def generate_teacher_pack(
    payload: TeachRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    jd_text = ""
    if payload.job_id is not None:
        job = db.get(Job, payload.job_id)
        if job is not None:
            jd_text = job.jd_text or ""
    gemini = build_llm_client(settings) if settings.app_env != "test" else None
    module = build_teacher_module(
        topic=payload.topic,
        role=payload.role,
        skill_level=payload.skill_level,
        jd_text=jd_text,
        gemini=gemini,
        check_urls=payload.check_urls,
    )
    syllabus_path, practice_path = write_training_docx_packs(settings.data_dir, module)
    row = TrainingContent(
        topic=module["topic"],
        role=module["role"],
        skill_level=module["skill_level"],
        job_id=payload.job_id,
        syllabus_path=str(syllabus_path),
        practice_path=str(practice_path),
        resources_json=module["resources"],
        content_json=module,
        ts=utc_now_iso(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_training(row)


@router.get("/download/{training_id}/{kind}", summary="Download generated syllabus or practice DOCX")
def download_training_doc(
    training_id: int,
    kind: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    row = db.get(TrainingContent, training_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Training pack not found.", "details": None})
    raw_path = row.syllabus_path if kind == "syllabus" else (row.practice_path if kind == "practice" else "")
    if not raw_path:
        raise HTTPException(status_code=400, detail={"code": "INVALID_KIND", "message": "Kind must be 'syllabus' or 'practice'.", "details": None})
    safe_path = resolve_under_base(settings.data_dir, Path(raw_path).resolve())
    if not safe_path.is_file():
        raise HTTPException(status_code=404, detail={"code": "FILE_MISSING", "message": "Training DOCX missing on disk.", "details": None})
    return FileResponse(path=safe_path, filename=safe_path.name)


@router.get("/reviews", summary="List uploaded practice file & document reviews")
def list_practice_reviews(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    revs = db.execute(select(PracticeReview).order_by(PracticeReview.id.desc()).limit(50)).scalars().all()
    out: list[dict[str, Any]] = []
    for rev in revs:
        up = db.get(UploadedPractice, rev.upload_id)
        out.append(_serialize_review(rev, up))
    return out


@router.post("/upload-review", status_code=status.HTTP_201_CREATED, summary="Upload practice code or prep document for AI review")
async def upload_and_review_practice(
    file: UploadFile = File(...),
    review_type: str = Form(default="code_review"),
    topic: str = Form(default=""),
    job_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    file_name = file.filename or "practice.txt"
    try:
        file_type, content_text = parse_uploaded_practice_file(file_name, raw_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "UNSUPPORTED_FILE", "message": str(exc), "details": None},
        ) from exc

    jd_text = ""
    if job_id is not None:
        job = db.get(Job, job_id)
        if job is not None:
            jd_text = job.jd_text or ""

    upload = UploadedPractice(
        file_name=file_name,
        file_type=file_type,
        content_text=content_text[:100_000],
        topic=topic.strip(),
        job_id=job_id,
        uploaded_at=utc_now_iso(),
    )
    db.add(upload)
    db.flush()

    score, rev_status, findings = evaluate_practice_or_document(
        file_name=file_name,
        file_type=file_type,
        content_text=content_text,
        review_type=review_type,
        topic=topic.strip(),
        jd_text=jd_text,
    )
    docx_path = write_review_docx(settings.data_dir, file_name, score, review_type, findings)
    rev = PracticeReview(
        upload_id=upload.id,
        job_id=job_id,
        review_type=review_type,
        score=score,
        status=rev_status,
        findings_json=findings,
        docx_path=str(docx_path),
        ts=utc_now_iso(),
    )
    db.add(rev)
    db.commit()
    db.refresh(rev)
    return _serialize_review(rev, upload)


@router.get("/reviews/{review_id}/download", summary="Download CodeReview DOCX report")
def download_review_docx(
    review_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    rev = db.get(PracticeReview, review_id)
    if rev is None or not rev.docx_path:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Review not found.", "details": None})
    safe_path = resolve_under_base(settings.data_dir, Path(rev.docx_path).resolve())
    if not safe_path.is_file():
        raise HTTPException(status_code=404, detail={"code": "FILE_MISSING", "message": "Review DOCX missing on disk.", "details": None})
    return FileResponse(path=safe_path, filename=safe_path.name)
