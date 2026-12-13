"""Learning & Interview-Practice Layer API endpoints (Tasks 11-20)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import (
    CompanyPlaybook,
    CurriculumWeek,
    DailyBriefing,
    DeliveryMetric,
    FactsLedger,
    Flashcard,
    InterviewSession,
    StoryBank,
    StoryVariant,
    StudyPack,
)
from app.services.interview_sim_service import start_mock_session, submit_mock_turn
from app.services.learning_engine_service import (
    export_curriculum_docx,
    generate_company_playbook,
    generate_curriculum_roadmap,
    generate_daily_briefing,
    generate_flashcards_for_job,
    generate_study_pack,
    get_due_flashcards,
    get_weakness_heatmap,
    review_flashcard_sm2,
    update_curriculum_week,
)
from app.services.llm_client import build_llm_client
from app.services.story_bank_service import (
    compute_story_strength,
    compute_text_embedding,
    export_story_bank_docx,
    extract_stories_from_ledger,
    match_stories_for_question,
    record_variant_score,
)
from app.utils.time_ist import utc_now_iso

router = APIRouter(
    prefix="/learning",
    tags=["learning"],
    dependencies=[Depends(verify_api_key)],
)


def _not_found(msg: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "NOT_FOUND", "message": msg, "details": None},
    )


def _docx_response(path_str: str | Path, filename: str) -> FileResponse:
    p = Path(path_str)
    if not p.exists():
        raise _not_found(f"Document not found on disk: {p.name}")
    return FileResponse(
        path=str(p),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,
    )


# ---------------------------------------------------------------------------
# Task 19 — Daily AI Career Coach Briefing
# ---------------------------------------------------------------------------


def _briefing_dict(row: DailyBriefing) -> dict[str, Any]:
    return {
        "id": row.id,
        "date": row.date,
        "brief": row.brief_json,
        "brief_text": row.brief_text,
        "ts": row.ts,
    }


@router.get("/briefing/today", summary="Get or generate today's Daily AI Coach Briefing")
def get_today_briefing(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    llm = build_llm_client(settings)
    row = generate_daily_briefing(db=db, llm=llm, force=False)
    return _briefing_dict(row)


@router.post("/briefing/generate", summary="Regenerate today's Daily AI Coach Briefing")
def regenerate_briefing(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    llm = build_llm_client(settings)
    row = generate_daily_briefing(db=db, llm=llm, force=True)
    return _briefing_dict(row)


# ---------------------------------------------------------------------------
# Tasks 13 & 18 — STAR Story Bank & Phrasing A/B Bandit
# ---------------------------------------------------------------------------


class StoryExtractRequest(BaseModel):
    ledger: dict[str, Any] | None = None


class StoryUpdateRequest(BaseModel):
    title: str | None = None
    star: dict[str, str] | None = None
    tags: list[str] | None = None
    is_approved: bool | None = None


class StoryMatchRequest(BaseModel):
    question: str = Field(..., min_length=2)
    top_k: int = Field(default=3, ge=1, le=10)


class VariantRateRequest(BaseModel):
    score: float = Field(..., ge=0.0, le=10.0)


def _story_dict(db: Session, st: StoryBank) -> dict[str, Any]:
    variants = db.execute(
        select(StoryVariant).where(StoryVariant.story_id == st.id).order_by(StoryVariant.id.asc())
    ).scalars().all()
    winner = None
    eligible = [v for v in variants if v.uses >= 5]
    if eligible:
        best = max(eligible, key=lambda v: v.avg_score)
        winner = best.variant_label
    return {
        "id": st.id,
        "title": st.title,
        "star": st.star_json,
        "strength_score": st.strength_score,
        "tags": st.tags_json,
        "source_bullet": st.source_bullet,
        "is_approved": st.is_approved,
        "ts": st.ts,
        "winning_variant": winner,
        "variants": [
            {
                "id": v.id,
                "story_id": v.story_id,
                "variant_label": v.variant_label,
                "text": v.text,
                "uses": v.uses,
                "avg_score": v.avg_score,
            }
            for v in variants
        ],
    }


@router.get("/stories", summary="List STAR Story Bank entries with A/B/C variants")
def list_stories(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(StoryBank).order_by(StoryBank.strength_score.desc(), StoryBank.id.desc())).scalars().all()
    return [_story_dict(db, r) for r in rows]


@router.post("/stories/extract", summary="Extract STAR stories from active Facts Ledger")
def extract_stories(
    payload: StoryExtractRequest | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    ledger = payload.ledger if payload and payload.ledger else None
    if ledger is None:
        latest = db.execute(select(FactsLedger).order_by(FactsLedger.id.desc()).limit(1)).scalar_one_or_none()
        ledger = latest.ledger_json if latest else {"experience": [], "projects": []}
    created = extract_stories_from_ledger(db=db, ledger=ledger)
    return [_story_dict(db, r) for r in created]


@router.patch("/stories/{story_id}", summary="Edit or approve a STAR story")
def update_story(
    story_id: int,
    payload: StoryUpdateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(StoryBank, story_id)
    if row is None:
        raise _not_found("STAR story not found.")
    if payload.title is not None:
        row.title = payload.title.strip() or row.title
    if payload.star is not None:
        row.star_json = payload.star
        row.strength_score = compute_story_strength(payload.star)
        combined = " ".join(str(v) for v in payload.star.values())
        row.embedding_json = compute_text_embedding(f"{row.title} {combined}")
    if payload.tags is not None:
        row.tags_json = payload.tags
    if payload.is_approved is not None:
        row.is_approved = payload.is_approved
    row.ts = utc_now_iso()
    db.commit()
    db.refresh(row)
    return _story_dict(db, row)


@router.post("/stories/match", summary="Match best STAR stories for an interview question")
def match_stories(payload: StoryMatchRequest, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return match_stories_for_question(db=db, question=payload.question, top_k=payload.top_k)


@router.post("/stories/{story_id}/variants/{variant_id}/rate", summary="Record A/B/C variant performance score")
def rate_story_variant(
    story_id: int,
    variant_id: int,
    payload: VariantRateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    variant = db.get(StoryVariant, variant_id)
    if variant is None or variant.story_id != story_id:
        raise _not_found("Story variant not found.")
    updated = record_variant_score(db=db, variant_id=variant_id, score=payload.score)
    if updated is None:
        raise _not_found("Story variant not found.")
    return {
        "id": updated.id,
        "story_id": updated.story_id,
        "variant_label": updated.variant_label,
        "text": updated.text,
        "uses": updated.uses,
        "avg_score": updated.avg_score,
    }


@router.get("/stories/export.docx", summary="Export STAR Story Bank to DOCX")
def download_story_bank_docx(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    path = export_story_bank_docx(db=db, data_dir=settings.data_dir)
    return _docx_response(path, "Story_Bank.docx")


# ---------------------------------------------------------------------------
# Tasks 11 & 12 — Mock Interview Chat & Voice Delivery Simulator
# ---------------------------------------------------------------------------


class StartInterviewRequest(BaseModel):
    job_id: int | None = None


class InterviewTurnRequest(BaseModel):
    answer_text: str = Field(..., min_length=1)
    audio_duration_sec: float | None = Field(default=None, gt=0)
    long_pauses: int = Field(default=0, ge=0)


def _session_dict(db: Session, sess: InterviewSession) -> dict[str, Any]:
    metrics = db.execute(
        select(DeliveryMetric).where(DeliveryMetric.session_id == sess.id).order_by(DeliveryMetric.turn.asc())
    ).scalars().all()
    return {
        "id": sess.id,
        "job_id": sess.job_id,
        "ts": sess.ts,
        "status": sess.status,
        "state": sess.state_json,
        "turns": sess.turns_json,
        "total_score": sess.total_score,
        "delivery_score": sess.delivery_score,
        "audio_path": sess.audio_path,
        "debrief": sess.debrief_json,
        "delivery_metrics": [
            {
                "turn": m.turn,
                "wpm": m.wpm,
                "filler_pct": m.filler_pct,
                "long_pauses": m.long_pauses,
                "combined_score": m.combined_score,
                "coaching_tips": m.coaching_tips_json,
            }
            for m in metrics
        ],
    }


@router.get("/interviews", summary="List mock interview sessions")
def list_interviews(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(InterviewSession).order_by(InterviewSession.id.desc()).limit(30)).scalars().all()
    return [_session_dict(db, r) for r in rows]


@router.post("/interviews/start", summary="Start a new role-specific mock interview session")
def create_interview(
    payload: StartInterviewRequest | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sess = start_mock_session(db=db, job_id=payload.job_id if payload else None)
    return _session_dict(db, sess)


@router.get("/interviews/{session_id}", summary="Get full mock interview session transcript & scores")
def get_interview(session_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    sess = db.get(InterviewSession, session_id)
    if sess is None:
        raise _not_found("Interview session not found.")
    return _session_dict(db, sess)


@router.post("/interviews/{session_id}/turn", summary="Submit text/transcript answer turn in mock interview")
def post_interview_turn(
    session_id: int,
    payload: InterviewTurnRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    llm = build_llm_client(settings)
    try:
        sess = submit_mock_turn(
            db=db,
            session_id=session_id,
            answer_text=payload.answer_text,
            audio_duration_sec=payload.audio_duration_sec,
            long_pauses=payload.long_pauses,
            data_dir=settings.data_dir,
            llm=llm,
        )
    except ValueError as exc:
        raise _not_found(str(exc)) from exc
    return _session_dict(db, sess)


@router.post("/interviews/{session_id}/voice-turn", summary="Submit voice audio + transcript turn with delivery scoring")
async def post_voice_turn(
    session_id: int,
    answer_text: str = Form(...),
    audio_duration_sec: float | None = Form(default=None),
    long_pauses: int = Form(default=0),
    audio_file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    audio_bytes = await audio_file.read() if audio_file is not None else None
    audio_name = audio_file.filename if audio_file is not None else None
    llm = build_llm_client(settings)
    try:
        sess = submit_mock_turn(
            db=db,
            session_id=session_id,
            answer_text=answer_text,
            audio_duration_sec=audio_duration_sec,
            long_pauses=long_pauses,
            audio_bytes=audio_bytes,
            audio_filename=audio_name,
            data_dir=settings.data_dir,
            llm=llm,
        )
    except ValueError as exc:
        raise _not_found(str(exc)) from exc
    return _session_dict(db, sess)


@router.get("/interviews/{session_id}/debrief.docx", summary="Download mock interview debrief DOCX")
def download_debrief_docx(
    session_id: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    sess = db.get(InterviewSession, session_id)
    if sess is None:
        raise _not_found("Interview session not found.")
    docx_path = (sess.debrief_json or {}).get("docx_path")
    if not docx_path:
        raise _not_found("Debrief DOCX is available once the mock interview completes.")
    return _docx_response(str(docx_path), f"MockDebrief_session_{session_id}.docx")


# ---------------------------------------------------------------------------
# Task 14 — Per-JD Study Packs
# ---------------------------------------------------------------------------


class GenerateStudyPackRequest(BaseModel):
    skill: str = Field(..., min_length=1)
    job_id: int | None = None


class UpdateStudyPackRequest(BaseModel):
    status: str = Field(..., pattern="^(Started|Completed|Practiced)$")


def _study_pack_dict(row: StudyPack) -> dict[str, Any]:
    return {
        "id": row.id,
        "skill": row.skill,
        "job_id": row.job_id,
        "docx_path": row.docx_path,
        "content": row.content_json,
        "resources": row.resources_json,
        "status": row.status,
        "ts": row.ts,
    }


@router.get("/study-packs", summary="List generated Study Packs")
def list_study_packs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(StudyPack).order_by(StudyPack.id.desc())).scalars().all()
    return [_study_pack_dict(r) for r in rows]


@router.post("/study-packs/generate", summary="Generate a URL-validated Study Pack DOCX for a gap skill")
def create_study_pack(
    payload: GenerateStudyPackRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    llm = build_llm_client(settings)
    row = generate_study_pack(
        db=db,
        skill=payload.skill,
        data_dir=settings.data_dir,
        job_id=payload.job_id,
        llm=llm,
    )
    return _study_pack_dict(row)


@router.patch("/study-packs/{pack_id}", summary="Update Study Pack progress status")
def update_study_pack_status(
    pack_id: int,
    payload: UpdateStudyPackRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(StudyPack, pack_id)
    if row is None:
        raise _not_found("Study pack not found.")
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return _study_pack_dict(row)


@router.get("/study-packs/{pack_id}/docx", summary="Download Study Pack DOCX")
def download_study_pack_docx(pack_id: int, db: Session = Depends(get_db)) -> FileResponse:
    row = db.get(StudyPack, pack_id)
    if row is None or not row.docx_path:
        raise _not_found("Study pack DOCX not found.")
    return _docx_response(row.docx_path, Path(row.docx_path).name)


# ---------------------------------------------------------------------------
# Task 15 — Flashcards & SM-2 Spaced Repetition
# ---------------------------------------------------------------------------


class GenerateFlashcardsRequest(BaseModel):
    job_id: int


class ReviewFlashcardRequest(BaseModel):
    rating: str = Field(..., pattern="^(again|hard|good|easy)$")


def _flashcard_dict(c: Flashcard) -> dict[str, Any]:
    return {
        "id": c.id,
        "front": c.front,
        "back": c.back,
        "source": c.source,
        "job_id": c.job_id,
        "ease": c.ease,
        "interval": c.interval,
        "next_review": c.next_review,
        "reps": c.reps,
        "ts": c.ts,
    }


@router.get("/flashcards/due", summary="Get daily SM-2 due flashcards (max 15)")
def list_due_flashcards(
    limit: int = Query(default=15, ge=1, le=15),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return [_flashcard_dict(c) for c in get_due_flashcards(db=db, limit=limit)]


@router.post("/flashcards/generate", summary="Generate concise <=60-word flashcards for a job")
def create_flashcards_for_job(
    payload: GenerateFlashcardsRequest,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    created = generate_flashcards_for_job(db=db, job_id=payload.job_id)
    return [_flashcard_dict(c) for c in created]


@router.post("/flashcards/{card_id}/review", summary="Rate a flashcard recall with SM-2 (again|hard|good|easy)")
def review_flashcard(
    card_id: int,
    payload: ReviewFlashcardRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    updated = review_flashcard_sm2(db=db, card_id=card_id, rating=payload.rating)
    if updated is None:
        raise _not_found("Flashcard not found.")
    return _flashcard_dict(updated)


# ---------------------------------------------------------------------------
# Task 16 — Company Interview Playbooks
# ---------------------------------------------------------------------------


class GeneratePlaybookRequest(BaseModel):
    company_name: str = Field(..., min_length=1)
    job_id: int | None = None


def _playbook_dict(row: CompanyPlaybook) -> dict[str, Any]:
    return {
        "company": row.company,
        "playbook": row.playbook_json,
        "sources": row.sources_json,
        "docx_path": row.docx_path,
        "ts": row.ts,
    }


@router.get("/playbooks", summary="List Company Interview Playbooks")
def list_playbooks(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(CompanyPlaybook).order_by(CompanyPlaybook.ts.desc())).scalars().all()
    return [_playbook_dict(r) for r in rows]


@router.post("/playbooks/generate", summary="Generate or refresh a source-cited Company Interview Playbook")
def create_playbook(
    payload: GeneratePlaybookRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    llm = build_llm_client(settings)
    row = generate_company_playbook(
        db=db,
        company_name=payload.company_name,
        data_dir=settings.data_dir,
        job_id=payload.job_id,
        llm=llm,
    )
    return _playbook_dict(row)


@router.get("/playbooks/{company}/docx", summary="Download Company Playbook DOCX")
def download_playbook_docx(company: str, db: Session = Depends(get_db)) -> FileResponse:
    row = db.get(CompanyPlaybook, company)
    if row is None or not row.docx_path:
        raise _not_found("Company playbook DOCX not found.")
    return _docx_response(row.docx_path, Path(row.docx_path).name)


# ---------------------------------------------------------------------------
# Task 17 — Weakness Heatmap
# ---------------------------------------------------------------------------


@router.get("/heatmap", summary="Get rolling 30-day topic weakness heatmap")
def read_heatmap(
    days: int = Query(default=30, ge=7, le=180),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return get_weakness_heatmap(db=db, days=days)


# ---------------------------------------------------------------------------
# Task 20 — 12-Week Skills Curriculum Roadmap
# ---------------------------------------------------------------------------


class UpdateCurriculumRequest(BaseModel):
    status: str = Field(..., pattern="^(Pending|Done|Partial|Skipped)$")


def _curriculum_dict(row: CurriculumWeek) -> dict[str, Any]:
    return {
        "id": row.id,
        "week_no": row.week_no,
        "theme": row.theme,
        "study_pack_id": row.study_pack_id,
        "project": row.project,
        "quiz": row.quiz_json,
        "cert_suggestion": row.cert_suggestion,
        "status": row.status,
        "ts": row.ts,
    }


@router.get("/curriculum", summary="List 12-week Skills Curriculum Roadmap")
def list_curriculum(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(CurriculumWeek).order_by(CurriculumWeek.week_no.asc())).scalars().all()
    return [_curriculum_dict(r) for r in rows]


@router.post("/curriculum/generate", summary="Generate 12-week Curriculum Roadmap from gap & weakness history")
def create_curriculum(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[dict[str, Any]]:
    llm = build_llm_client(settings)
    rows = generate_curriculum_roadmap(db=db, data_dir=settings.data_dir, llm=llm)
    return [_curriculum_dict(r) for r in rows]


@router.patch("/curriculum/{week_id}", summary="Update week completion status (auto-rebalances on Skipped)")
def patch_curriculum_week(
    week_id: int,
    payload: UpdateCurriculumRequest,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = update_curriculum_week(db=db, week_id=week_id, new_status=payload.status)
    if not rows:
        raise _not_found("Curriculum week not found.")
    return [_curriculum_dict(r) for r in rows]


@router.get("/curriculum/export.docx", summary="Export 12-week Curriculum Roadmap DOCX")
def download_curriculum_docx(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    path = export_curriculum_docx(db=db, data_dir=settings.data_dir)
    return _docx_response(path, "Curriculum_Roadmap_12_Weeks.docx")
