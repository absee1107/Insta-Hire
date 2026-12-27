"""Task 34 API Router: Adaptive Mastery Path, Labs, Socratic Tutor, Interviewer Modes & Written Grader."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, verify_api_key
from app.models import LabAttempt, PracticeLab, SocraticSession, WrittenAnswer
from app.services.trainer_advanced_service import (
    INTERVIEWER_MODES,
    apply_mastery_quiz_result,
    generate_lab_spec,
    grade_lab_submission,
    grade_written_answer,
    next_socratic_turn,
    plan_next_mastery_skill,
)
from app.utils.time_ist import utc_now_iso

router = APIRouter(
    prefix="/training/advanced",
    tags=["training-advanced"],
    dependencies=[Depends(verify_api_key)],
)


class MasteryQuizSubmit(BaseModel):
    skill: str
    answers: list[int]
    user_id: str = "default-user"


class LabCreateRequest(BaseModel):
    skill: str = Field(..., min_length=2, max_length=120)


class LabSubmitRequest(BaseModel):
    submitted_text: str


class SocraticStartRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=120)


class SocraticTurnRequest(BaseModel):
    answer: str


class WrittenAnswerRequest(BaseModel):
    question: str = Field(..., min_length=5)
    answer: str
    topic: str = ""
    interviewer_mode: str = "Strict Technical"


@router.get("/mastery", summary="Feature 1: Adaptive mastery board & next deterministic lesson")
def get_mastery_plan(
    user_id: str = Query(default="default-user"),
    skills: str = Query(default=""),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    target = [s.strip() for s in skills.split(",") if s.strip()] if skills else None
    return plan_next_mastery_skill(db, user_id, target_skills=target)


@router.post("/mastery/quiz", summary="Feature 1: Submit 5-question diagnostic & update mastery (+20/-5)")
def submit_mastery_quiz(payload: MasteryQuizSubmit, db: Session = Depends(get_db)) -> dict[str, Any]:
    return apply_mastery_quiz_result(db, payload.user_id, payload.skill, payload.answers)


@router.get("/labs", summary="Feature 2: List generated hands-on labs")
def list_labs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    labs = db.execute(select(PracticeLab).order_by(PracticeLab.id.desc()).limit(30)).scalars().all()
    out: list[dict[str, Any]] = []
    for lab in labs:
        attempts = db.execute(
            select(LabAttempt).where(LabAttempt.lab_id == lab.id).order_by(LabAttempt.id.desc()).limit(3)
        ).scalars().all()
        out.append(
            {
                "id": lab.id,
                "skill": lab.skill,
                "title": lab.title,
                "language": lab.language,
                "task_description": lab.task_description,
                "starter_code": lab.starter_code,
                "tests": lab.tests_json,
                "rubric": lab.rubric_json,
                "attempts": [
                    {"id": a.id, "score": a.score, "status": a.status, "feedback": a.feedback_json, "ts": a.ts}
                    for a in attempts
                ],
                "ts": lab.ts,
            }
        )
    return out


@router.post("/labs", status_code=status.HTTP_201_CREATED, summary="Feature 2: Generate hands-on lab for skill")
def create_lab(payload: LabCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    spec = generate_lab_spec(payload.skill)
    lab = PracticeLab(
        skill=payload.skill.strip(),
        title=spec["title"],
        language=spec["language"],
        task_description=spec["task_description"],
        starter_code=spec["starter_code"],
        tests_json=spec["tests"],
        rubric_json=spec["rubric"],
        ts=utc_now_iso(),
    )
    db.add(lab)
    db.commit()
    db.refresh(lab)
    return {
        "id": lab.id,
        "skill": lab.skill,
        "title": lab.title,
        "language": lab.language,
        "task_description": lab.task_description,
        "starter_code": lab.starter_code,
        "tests": lab.tests_json,
        "rubric": lab.rubric_json,
        "attempts": [],
        "ts": lab.ts,
    }


@router.post("/labs/{lab_id}/submit", summary="Feature 2: Auto-grade lab submission")
def submit_lab(lab_id: int, payload: LabSubmitRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    lab = db.get(PracticeLab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Lab not found.", "details": None})
    score, att_status, feedback = grade_lab_submission(lab.language, payload.submitted_text, lab.tests_json)
    att = LabAttempt(
        lab_id=lab.id,
        submitted_text=payload.submitted_text[:50_000],
        score=score,
        status=att_status,
        feedback_json=feedback,
        ts=utc_now_iso(),
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return {"id": att.id, "lab_id": lab.id, "score": att.score, "status": att.status, "feedback": att.feedback_json, "ts": att.ts}


@router.get("/modes", summary="Feature 7: List interviewer personality modes")
def list_interviewer_modes() -> dict[str, Any]:
    return {"modes": INTERVIEWER_MODES}


@router.post("/socratic/start", status_code=status.HTTP_201_CREATED, summary="Feature 6: Start Socratic tutor session")
def start_socratic(payload: SocraticStartRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    res = next_socratic_turn(payload.topic.strip(), [], "")
    sess = SocraticSession(
        topic=payload.topic.strip(),
        mode="Socratic",
        turns_json=res["turns"],
        completed=res["completed"],
        summary=res["summary"],
        ts=utc_now_iso(),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return {
        "id": sess.id,
        "topic": sess.topic,
        "turns": sess.turns_json,
        "completed": sess.completed,
        "summary": sess.summary,
    }


@router.post("/socratic/{session_id}/turn", summary="Feature 6: Submit answer to Socratic tutor")
def socratic_turn(session_id: int, payload: SocraticTurnRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    sess = db.get(SocraticSession, session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Socratic session not found.", "details": None})
    turns = list(sess.turns_json or [])
    res = next_socratic_turn(sess.topic, turns, payload.answer)
    sess.turns_json = res["turns"]
    sess.completed = res["completed"]
    sess.summary = res["summary"]
    db.commit()
    db.refresh(sess)
    return {
        "id": sess.id,
        "topic": sess.topic,
        "turns": sess.turns_json,
        "completed": sess.completed,
        "summary": sess.summary,
    }


@router.get("/written-answers", summary="Feature 8: List graded written answers")
def list_written_answers(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(WrittenAnswer).order_by(WrittenAnswer.id.desc()).limit(30)).scalars().all()
    return [
        {
            "id": r.id,
            "question": r.question,
            "answer": r.answer,
            "topic": r.topic,
            "interviewer_mode": r.interviewer_mode,
            "score": r.score,
            "status": r.status,
            "feedback": r.feedback_json,
            "ts": r.ts,
        }
        for r in rows
    ]


@router.post("/written-answers", status_code=status.HTTP_201_CREATED, summary="Feature 8: Grade long-form written answer")
def submit_written_answer(payload: WrittenAnswerRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    score, w_status, feedback = grade_written_answer(payload.question, payload.answer, payload.interviewer_mode)
    row = WrittenAnswer(
        question=payload.question.strip(),
        answer=payload.answer.strip(),
        topic=payload.topic.strip(),
        interviewer_mode=payload.interviewer_mode,
        score=score,
        status=w_status,
        feedback_json=feedback,
        ts=utc_now_iso(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "question": row.question,
        "answer": row.answer,
        "topic": row.topic,
        "interviewer_mode": row.interviewer_mode,
        "score": row.score,
        "status": row.status,
        "feedback": row.feedback_json,
        "ts": row.ts,
    }
