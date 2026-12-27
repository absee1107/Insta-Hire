"""Resume upload, activation, and Facts Ledger API endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import FactsLedger, Resume
from app.schemas.resumes import FactsLedgerRead, ResumeRead
from app.services.facts_ledger import (
    copy_base_resume_to_master,
    get_active_ledger,
    ledger_material_hash,
    write_master_ledger_file,
)
from app.services.resume_parser import (
    ALLOWED_RESUME_EXTENSIONS,
    MAX_RESUME_BYTES,
    extract_resume_text,
    parse_resume_to_ledger,
)
from app.utils.hashing import sha256_bytes
from app.utils.time_ist import format_ist, utc_now, utc_now_iso

router = APIRouter(
    prefix="/resumes",
    tags=["resumes"],
    dependencies=[Depends(verify_api_key)],
)


@router.get("", response_model=list[ResumeRead], summary="List uploaded resumes")
def list_resumes(db: Session = Depends(get_db)) -> list[ResumeRead]:
    """Return uploaded resumes ordered newest first."""
    resumes = db.execute(select(Resume).order_by(Resume.id.desc())).scalars().all()
    items: list[ResumeRead] = []
    for res in resumes:
        latest_ledger = db.execute(
            select(FactsLedger)
            .where(FactsLedger.resume_id == res.id)
            .order_by(FactsLedger.version.desc(), FactsLedger.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        items.append(
            ResumeRead(
                id=res.id,
                file_path=res.file_path,
                sha256=res.sha256,
                uploaded_at=res.uploaded_at,
                is_active=res.is_active,
                ledger_version=latest_ledger.version if latest_ledger else None,
            )
        )
    return items


@router.post(
    "",
    response_model=ResumeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload today's resume and parse into Facts Ledger",
)
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ResumeRead:
    """Validate upload, copy to Master folder, parse Facts Ledger, and mark active."""
    filename = file.filename or "resume.txt"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_FILE_TYPE",
                "message": f"Unsupported file type {ext!r}. Allowed: .docx, .pdf, .txt, .md",
                "details": None,
            },
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_FILE", "message": "Uploaded resume is empty.", "details": None},
        )
    if len(content) > MAX_RESUME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "code": "FILE_TOO_LARGE",
                "message": "Resume exceeds 10 MB upload limit.",
                "details": {"max_bytes": MAX_RESUME_BYTES},
            },
        )

    yyyymmdd = format_ist(utc_now(), "%Y%m%d")
    saved_path = copy_base_resume_to_master(settings.data_dir, content, yyyymmdd, ext)
    raw_text = extract_resume_text(saved_path)
    ledger_dict = parse_resume_to_ledger(raw_text)

    prev = get_active_ledger(db)
    materially_changed = True
    if prev is not None:
        _, prev_ledger = prev
        materially_changed = ledger_material_hash(ledger_dict) != ledger_material_hash(
            prev_ledger.ledger_json
        )

    for existing in db.execute(select(Resume).where(Resume.is_active.is_(True))).scalars():
        existing.is_active = False

    resume = Resume(
        file_path=str(saved_path),
        sha256=sha256_bytes(content),
        uploaded_at=utc_now_iso(),
        parsed_json={"raw_text_length": len(raw_text), "materially_changed": materially_changed},
        is_active=True,
    )
    db.add(resume)
    db.flush()

    ledger_row = FactsLedger(
        resume_id=resume.id,
        ledger_json=ledger_dict,
        version=1,
    )
    db.add(ledger_row)
    db.commit()

    write_master_ledger_file(settings.data_dir, ledger_dict)

    from app.services.gcs_state import sync_master_resume_to_gcs

    sync_master_resume_to_gcs(settings, saved_path, filename)

    return ResumeRead(
        id=resume.id,
        file_path=resume.file_path,
        sha256=resume.sha256,
        uploaded_at=resume.uploaded_at,
        is_active=resume.is_active,
        ledger_version=ledger_row.version,
        materially_changed=materially_changed,
    )


@router.get("/{resume_id}/ledger", response_model=FactsLedgerRead, summary="Get Facts Ledger")
def get_resume_ledger(resume_id: int, db: Session = Depends(get_db)) -> FactsLedgerRead:
    """Return the latest parsed Facts Ledger for a resume."""
    ledger = db.execute(
        select(FactsLedger)
        .where(FactsLedger.resume_id == resume_id)
        .order_by(FactsLedger.version.desc(), FactsLedger.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if ledger is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "NOT_FOUND",
                "message": f"Facts Ledger not found for resume {resume_id}.",
                "details": None,
            },
        )
    return FactsLedgerRead(
        id=ledger.id,
        resume_id=ledger.resume_id,
        version=ledger.version,
        ledger=ledger.ledger_json,
    )


@router.post("/{resume_id}/activate", response_model=ResumeRead, summary="Activate a resume")
def activate_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ResumeRead:
    """Mark the given resume active and sync Master/Facts_Ledger.json."""
    target = db.get(Resume, resume_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Resume not found.", "details": None},
        )
    for existing in db.execute(select(Resume).where(Resume.is_active.is_(True))).scalars():
        existing.is_active = False
    target.is_active = True
    db.commit()

    ledger = db.execute(
        select(FactsLedger)
        .where(FactsLedger.resume_id == target.id)
        .order_by(FactsLedger.version.desc(), FactsLedger.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if ledger is not None:
        write_master_ledger_file(settings.data_dir, ledger.ledger_json)

    return ResumeRead(
        id=target.id,
        file_path=target.file_path,
        sha256=target.sha256,
        uploaded_at=target.uploaded_at,
        is_active=target.is_active,
        ledger_version=ledger.version if ledger else None,
    )
