"""Tasks 11, 12, & 17: Mock Interview Chat, Voice Delivery Scoring, & Adaptive Topic Tracking."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Application,
    Company,
    DeliveryMetric,
    Flashcard,
    InterviewSession,
    Job,
    JobScore,
    TopicScore,
)
from app.services.llm_client import LLMClient
from app.services.story_bank_service import match_stories_for_question, select_story_variant_bandit
from app.utils.paths import non_overwriting_path
from app.utils.time_ist import utc_now_iso

FILLER_WORDS = ("um", "uh", "like", "you know", "basically", "actually", "literally")
_METRIC_RE = re.compile(r"\b\d+(?:\.\d+)?(?:%|x|\+)?\b", re.IGNORECASE)


def _build_question_plan(
    db: Session,
    job: Job | None,
    company: Company | None,
) -> list[dict[str, str]]:
    """Build 10-question state machine across Rounds 1-4 (Tech, Architecture, Behavioral, Gap)."""
    comp_name = company.name if company else "the target company"
    role_title = job.title if job else "GenAI / Data Architect"
    prep_json: dict[str, Any] = {}
    matched: list[str] = ["GenAI", "Databricks", "SQL"]
    gaps: list[str] = ["Distributed scale edge cases", "Domain compliance"]

    if job is not None:
        app = db.execute(
            select(Application).where(Application.job_id == job.id).limit(1)
        ).scalar_one_or_none()
        if app and app.interview_prep_json:
            prep_json = app.interview_prep_json
        score = db.execute(
            select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
        ).scalar_one_or_none()
        if score:
            if score.matched_json:
                matched = score.matched_json
            if score.gaps_json:
                gaps = score.gaps_json

    plan: list[dict[str, str]] = []

    # Round 1: 3 Technical
    tech_qs = prep_json.get("technical_questions", [])
    for idx in range(3):
        if idx < len(tech_qs):
            plan.append(
                {
                    "round": "1_technical",
                    "topic": str(tech_qs[idx].get("skill", matched[0])),
                    "question": str(tech_qs[idx].get("question", "")),
                }
            )
        else:
            sk = matched[idx % len(matched)]
            plan.append(
                {
                    "round": "1_technical",
                    "topic": sk,
                    "question": f"For {role_title} at {comp_name}, explain your production architecture and trade-offs using {sk}.",
                }
            )

    # Round 2: 2 Architecture / System-Design
    design_qs = prep_json.get("system_design_questions", [])
    for idx in range(2):
        q = (
            str(design_qs[idx])
            if idx < len(design_qs)
            else f"Design a scalable, fault-tolerant AI & data platform for {comp_name} ({role_title})."
        )
        plan.append({"round": "2_architecture", "topic": "Architecture", "question": q})

    # Round 3: 3 Behavioral (STAR)
    beh_qs = prep_json.get("behavioral_questions", [])
    for idx in range(3):
        q = (
            str(beh_qs[idx])
            if idx < len(beh_qs)
            else "Describe a high-stakes technical trade-off while leading 2 concurrent projects (use STAR)."
        )
        plan.append({"round": "3_behavioral", "topic": "Behavioral_STAR", "question": q})

    # Round 4: 2 Gap-drill
    gap_qs = prep_json.get("gap_drill_questions", [])
    for idx in range(2):
        if idx < len(gap_qs):
            plan.append(
                {
                    "round": "4_gap_drill",
                    "topic": str(gap_qs[idx].get("gap", "GapSkill")),
                    "question": str(gap_qs[idx].get("question", "")),
                }
            )
        else:
            g = gaps[idx % len(gaps)]
            plan.append(
                {
                    "round": "4_gap_drill",
                    "topic": g,
                    "question": f"This JD emphasizes {g}; how does your current background transfer and how would you close any gap?",
                }
            )

    return plan


def evaluate_answer_rubric(
    question: str,
    answer: str,
    round_name: str,
    llm: LLMClient | None = None,
) -> tuple[dict[str, float], float, str | None]:
    """Score answer 0-10 across 5 rubric dimensions and decide adaptive follow-up."""
    words = len(answer.split())
    has_metrics = bool(_METRIC_RE.search(answer))
    low = answer.lower()
    has_star = any(k in low for k in ("situation", "task", "action", "result", "because", "therefore", "led", "delivered"))
    has_arch = any(k in low for k in ("architecture", "pipeline", "latency", "cache", "index", "model", "schema", "trade-off"))

    clarity = min(10.0, 5.0 + (words / 20.0))
    structure = 8.5 if (has_star or words >= 35) else 5.5
    technical_depth = 8.5 if (has_arch or words >= 45) else 5.5
    evidence_metrics = 9.0 if has_metrics else 4.5
    jd_relevance = 8.0 if words >= 25 else 5.0

    rubric = {
        "clarity": round(clarity, 1),
        "structure": round(structure, 1),
        "technical_depth": round(technical_depth, 1),
        "evidence_metrics": round(evidence_metrics, 1),
        "jd_relevance": round(jd_relevance, 1),
    }
    avg = round(sum(rubric.values()) / len(rubric), 1)

    if llm and llm.is_configured and words >= 8:
        prompt = (
            f"Score this mock interview answer (0-10) on clarity, structure, technical_depth, evidence_metrics, jd_relevance.\n"
            f"Round: {round_name}\nQuestion: {question}\nAnswer: {answer}\n"
            "Return JSON with keys: score (0-10 float), followup (string or null)."
        )
        raw = llm.generate("Return strictly valid JSON only.", prompt)
        if raw:
            cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict) and "score" in parsed:
                    avg = round(max(0.0, min(10.0, float(parsed["score"]))), 1)
                    fu = parsed.get("followup")
                    return rubric, avg, str(fu) if fu else None
            except (json.JSONDecodeError, ValueError, TypeError):
                pass

    # Deterministic adaptive follow-up rules (Task 11.3)
    followup: str | None = None
    if not has_metrics:
        followup = "What was the measurable impact (latency, cost, revenue, or team SLA)?"
    elif words < 30 or not has_arch:
        followup = "Walk me through the architecture decisions and key trade-offs you made."
    elif round_name == "3_behavioral" and not has_star:
        followup = "Can you clarify your exact personal Action and the final Result?"

    return rubric, avg, followup


def compute_delivery_metrics(
    transcript: str,
    duration_seconds: float,
    long_pauses: int = 0,
) -> tuple[float, float, int, float, list[str]]:
    """Compute Task 12 voice delivery metrics: WPM, filler %, pauses, and coaching tips."""
    words = transcript.split()
    word_count = max(1, len(words))
    minutes = max(0.1, duration_seconds / 60.0)
    wpm = round(word_count / minutes, 1)

    low = transcript.lower()
    filler_hits = sum(
        len(re.findall(rf"\b{re.escape(fw)}\b", low))
        for fw in FILLER_WORDS
    )
    filler_pct = round((filler_hits / word_count) * 100.0, 1)

    delivery = 10.0
    tips: list[str] = []
    if wpm > 175:
        delivery -= 2.0
        tips.append(f"Pace was {wpm} wpm (target 130-160 wpm) — pause briefly between points.")
    elif wpm < 105:
        delivery -= 1.5
        tips.append(f"Pace was {wpm} wpm (target 130-160 wpm) — tighten transitions.")

    if filler_pct > 5.0:
        delivery -= 2.5
        tips.append(f"Filler word density {filler_pct}% (>5% threshold) — replace 'um/like' with silent pauses.")

    if long_pauses > 3:
        delivery -= 1.5
        tips.append(f"Detected {long_pauses} long pauses (>2s) — anchor answers with STAR headers.")

    if not tips:
        tips.append(f"Strong delivery: {wpm} wpm, {filler_pct}% fillers, {long_pauses} long pauses.")

    return wpm, filler_pct, long_pauses, round(max(0.0, delivery), 1), tips


def start_mock_session(
    db: Session,
    job_id: int | None = None,
) -> InterviewSession:
    """Bootstrap a stateful multi-turn mock interview session (Task 11)."""
    job = db.get(Job, job_id) if job_id else None
    company = db.get(Company, job.company_id) if job else None
    plan = _build_question_plan(db, job, company)

    first_q = plan[0]
    matched_stories = match_stories_for_question(db, first_q["question"], top_k=3)
    bandit_variant = (
        select_story_variant_bandit(db, matched_stories[0]["story_id"])
        if matched_stories
        else None
    )

    state = {
        "question_index": 0,
        "difficulty": "standard",
        "awaiting_followup": False,
        "followups_asked": 0,
        "plan": plan,
    }
    opening_turn = {
        "turn": 1,
        "speaker": "interviewer",
        "round": first_q["round"],
        "topic": first_q["topic"],
        "question": first_q["question"],
        "suggested_stories": matched_stories,
        "suggested_variant": (
            {
                "variant_id": bandit_variant.id,
                "label": bandit_variant.variant_label,
                "text": bandit_variant.text,
            }
            if bandit_variant
            else None
        ),
    }

    session = InterviewSession(
        job_id=job_id,
        ts=utc_now_iso(),
        status="IN_PROGRESS",
        state_json=state,
        turns_json=[opening_turn],
        total_score=0.0,
    )
    db.add(session)
    db.commit()
    return session


def _auto_create_adaptive_practice(db: Session, topic: str, job_id: int | None) -> None:
    """Task 17: when a topic averages < 7.0, auto-generate 2 adaptive flashcards."""
    existing = db.execute(
        select(Flashcard).where(Flashcard.source == f"Adaptive:{topic}").limit(2)
    ).scalars().all()
    if len(existing) >= 2:
        return
    db.add(
        Flashcard(
            front=f"[{topic}] What measurable production metrics and trade-offs should you cite?",
            back="Lead with latency/cost/SLA numbers from your Facts Ledger, architecture choices, and failure-mode handling.",
            source=f"Adaptive:{topic}",
            job_id=job_id,
            next_review=utc_now_iso(),
        )
    )


def submit_mock_turn(
    db: Session,
    session_id: int,
    answer_text: str,
    audio_duration_sec: float | None = None,
    long_pauses: int = 0,
    audio_bytes: bytes | None = None,
    audio_filename: str | None = None,
    data_dir: Path | None = None,
    llm: LLMClient | None = None,
) -> InterviewSession:
    """Score candidate turn, log TopicScore/DeliveryMetric, emit adaptive follow-up or debrief."""
    session = db.get(InterviewSession, session_id)
    if session is None:
        raise ValueError("Interview session not found")
    if session.status == "COMPLETED":
        return session

    state = dict(session.state_json)
    turns = list(session.turns_json)
    plan: list[dict[str, str]] = state.get("plan", [])
    q_idx = int(state.get("question_index", 0))
    current_q = plan[q_idx] if q_idx < len(plan) else {"round": "wrap", "topic": "General", "question": ""}

    rubric, content_score, followup = evaluate_answer_rubric(
        question=current_q["question"],
        answer=answer_text,
        round_name=current_q["round"],
        llm=llm,
    )

    # Task 12 delivery metrics
    combined_score = content_score
    delivery_payload: dict[str, Any] | None = None
    if audio_duration_sec and audio_duration_sec > 0:
        wpm, filler_pct, pauses, del_score, tips = compute_delivery_metrics(
            answer_text, audio_duration_sec, long_pauses
        )
        combined_score = round((0.6 * content_score) + (0.4 * del_score), 1)
        delivery_payload = {
            "wpm": wpm,
            "filler_pct": filler_pct,
            "long_pauses": pauses,
            "delivery_score": del_score,
            "combined_score": combined_score,
            "coaching_tips": tips,
        }
        db.add(
            DeliveryMetric(
                session_id=session.id,
                turn=len(turns),
                wpm=wpm,
                filler_pct=filler_pct,
                long_pauses=pauses,
                combined_score=combined_score,
                coaching_tips_json=tips,
                ts=utc_now_iso(),
            )
        )
        session.delivery_score = del_score

    if audio_bytes and data_dir:
        audio_dir = data_dir / "Learning" / "Audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        ext = Path(audio_filename or "recording.webm").suffix or ".webm"
        audio_target = non_overwriting_path(audio_dir / f"session_{session.id}_turn_{len(turns)}{ext}")
        audio_target.write_bytes(audio_bytes)
        session.audio_path = str(audio_target)

    # Record answer turn
    turns.append(
        {
            "turn": len(turns) + 1,
            "speaker": "candidate",
            "round": current_q["round"],
            "topic": current_q["topic"],
            "answer": answer_text,
            "rubric": rubric,
            "content_score": content_score,
            "delivery": delivery_payload,
            "combined_score": combined_score,
        }
    )

    # Task 17 topic score tracking & adaptive trigger
    db.add(
        TopicScore(
            topic=current_q["topic"],
            score=content_score,
            window="30d",
            session_id=session.id,
            ts=utc_now_iso(),
        )
    )
    if content_score < 7.0:
        _auto_create_adaptive_practice(db, current_q["topic"], session.job_id)

    # Adaptive follow-up vs advancing to next planned question
    awaiting_followup = bool(state.get("awaiting_followup", False))
    followups_asked = int(state.get("followups_asked", 0))

    if followup and not awaiting_followup:
        state["awaiting_followup"] = True
        state["followups_asked"] = followups_asked + 1
        turns.append(
            {
                "turn": len(turns) + 1,
                "speaker": "interviewer",
                "round": current_q["round"],
                "topic": current_q["topic"],
                "is_followup": True,
                "question": followup,
                "suggested_stories": match_stories_for_question(db, followup, top_k=2),
            }
        )
    else:
        state["awaiting_followup"] = False
        if content_score >= 8.0:
            state["difficulty"] = "hard"
        q_idx += 1
        state["question_index"] = q_idx
        if q_idx < len(plan):
            next_q = plan[q_idx]
            stories = match_stories_for_question(db, next_q["question"], top_k=3)
            bandit = select_story_variant_bandit(db, stories[0]["story_id"]) if stories else None
            turns.append(
                {
                    "turn": len(turns) + 1,
                    "speaker": "interviewer",
                    "round": next_q["round"],
                    "topic": next_q["topic"],
                    "question": next_q["question"],
                    "suggested_stories": stories,
                    "suggested_variant": (
                        {
                            "variant_id": bandit.id,
                            "label": bandit.variant_label,
                            "text": bandit.text,
                        }
                        if bandit
                        else None
                    ),
                }
            )
        else:
            # Session complete -> compute debrief & save DOCX
            candidate_turns = [t for t in turns if t.get("speaker") == "candidate"]
            avg_total = (
                round(sum(float(t["combined_score"]) for t in candidate_turns) / len(candidate_turns), 1)
                if candidate_turns
                else 0.0
            )
            sorted_turns = sorted(candidate_turns, key=lambda t: float(t["combined_score"]), reverse=True)
            strengths = [
                f"{t['topic']} ({t['combined_score']}/10)"
                for t in sorted_turns[:3]
            ]
            gaps = [
                f"{t['topic']} ({t['combined_score']}/10) — add quantified outcomes & architecture depth"
                for t in list(reversed(sorted_turns))[:3]
            ]
            redo_qs = [
                next(
                    (
                        prev.get("question", "")
                        for prev in reversed(turns[: turns.index(t)])
                        if prev.get("speaker") == "interviewer"
                    ),
                    t["topic"],
                )
                for t in list(reversed(sorted_turns))[:2]
            ]
            debrief = {
                "total_score": avg_total,
                "followups_completed": state["followups_asked"],
                "top_strengths": strengths,
                "top_gaps": gaps,
                "redo_questions": redo_qs,
                "suggested_reading": [f"Study Pack: {t['topic']}" for t in list(reversed(sorted_turns))[:2]],
            }
            if data_dir:
                debrief_dir = data_dir / "Learning" / "MockDebriefs"
                debrief_dir.mkdir(parents=True, exist_ok=True)
                docx_path = non_overwriting_path(debrief_dir / f"MockDebrief_session_{session.id}.docx")
                doc = DocxDocument()
                doc.add_heading(f"Mock Interview Debrief — Session #{session.id}", level=1)
                doc.add_paragraph(f"Overall Score: {avg_total}/10")
                doc.add_heading("Top 3 Strengths", level=2)
                for s in strengths:
                    doc.add_paragraph(s, style="List Bullet")
                doc.add_heading("Top 3 Gaps", level=2)
                for g in gaps:
                    doc.add_paragraph(g, style="List Bullet")
                doc.add_heading("Practice Questions to Redo", level=2)
                for q in redo_qs:
                    doc.add_paragraph(q, style="List Bullet")
                doc.save(str(docx_path))
                debrief["docx_path"] = str(docx_path)

            session.total_score = avg_total
            session.debrief_json = debrief
            session.status = "COMPLETED"

    session.state_json = state
    session.turns_json = turns
    db.commit()
    return session
