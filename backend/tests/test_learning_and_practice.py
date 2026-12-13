"""Comprehensive tests covering Tasks 11-20 (Learning & Interview-Practice Layer)."""

from __future__ import annotations

from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import (
    Application,
    ApplicationStatus,
    Company,
    CurriculumWeek,
    DeliveryMetric,
    FactsLedger,
    Flashcard,
    Job,
    JobScore,
    Resume,
    ScoreDecision,
    StudyPack,
    TopicScore,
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
from app.services.story_bank_service import (
    export_story_bank_docx,
    extract_stories_from_ledger,
    match_stories_for_question,
    record_variant_score,
    select_story_variant_bandit,
)


@pytest.fixture()
def offline_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "learning_test.db"
    return Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("learning-secret-key"),
        database_url=f"sqlite:///{db_file.as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
        send_mode="DRAFT_ONLY",
    )


@pytest.fixture()
def db_and_client(offline_settings: Settings) -> Generator[tuple[Session, TestClient, Settings], None, None]:
    app = create_app(settings=offline_settings)
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as tc:
        with app.state.session_factory() as db:
            yield db, tc, offline_settings


def _seed_candidate_and_job(db: Session, tmp_path: Path) -> tuple[Job, dict]:
    resume = Resume(
        file_path=str(tmp_path / "resume.pdf"),
        sha256="abc123learning",
        parsed_json={"name": "Candidate"},
        is_active=True,
    )
    db.add(resume)
    db.flush()

    ledger_data = {
        "experience": [
            {
                "employer": "FinServe India",
                "title": "GenAI Solution Architect",
                "bullets": [
                    "Architected Azure OpenAI RAG assistant reducing analyst research latency by 45% across 200 users.",
                    "Migrated 180 SAS jobs to Databricks Lakehouse on Azure cutting compute spend 32%.",
                ],
            }
        ],
        "projects": [
            {
                "name": "Enterprise Knowledge Copilot",
                "role": "Lead Architect (Leading 2 concurrent projects)",
                "outcome": "Delivered 99.4% schema accuracy and saved 120 hours/week",
                "tech": ["Azure OpenAI", "Databricks", "GCP Vertex AI", "Power BI"],
            }
        ],
    }
    db.add(FactsLedger(resume_id=resume.id, ledger_json=ledger_data, version=1))

    comp = Company(
        name="ApexAI Labs",
        domain="apexailabs.in",
        website="https://apexailabs.in",
        industry="AI SaaS",
    )
    db.add(comp)
    db.flush()

    job = Job(
        company_id=comp.id,
        source_portal="Direct",
        source_job_id="APEX-101",
        title="Principal GenAI Architect",
        location="Bengaluru",
        work_mode="Hybrid",
        url="https://apexailabs.in/careers/genai-architect",
        jd_text="Seeking Principal GenAI Architect with Azure OpenAI, RAG, Databricks, LangGraph, GCP, MLflow.",
        keywords_json=["Azure OpenAI", "RAG", "Databricks", "LangGraph"],
        jd_hash="hash-apex-101",
        dedupe_key="dedupe-apex-101",
    )
    db.add(job)
    db.flush()

    db.add(
        JobScore(
            job_id=job.id,
            total=86,
            skills=35,
            seniority=22,
            domain=13,
            location=9,
            quality=7,
            matched_json=["Azure OpenAI", "Databricks"],
            gaps_json=["RAG", "LangGraph"],
            decision=ScoreDecision.APPLY,
            reason="Strong fit",
        )
    )
    db.add(
        Application(
            job_id=job.id,
            status=ApplicationStatus.APPLIED,
            interview_prep_json={
                "technical_questions": [
                    {"skill": "RAG", "question": "How do you ground RAG responses and evaluate hallucinations?"},
                    {"skill": "Databricks", "question": "How do you optimize Delta Lake merge throughput?"},
                    {"skill": "Azure OpenAI", "question": "How do you enforce token rate limits across business units?"},
                ],
                "system_design_questions": [
                    "Design a multi-tenant GenAI gateway on Azure.",
                    "Design a Databricks Lakehouse streaming ingestion topology.",
                ],
                "behavioral_questions": [
                    "Tell me about leading 2 concurrent AI delivery streams.",
                    "Describe a critical production failure and recovery.",
                    "How did you handle conflicting executive priorities?",
                ],
                "gap_drill_questions": [
                    {"skill": "LangGraph", "question": "How would you structure cyclical agent state in LangGraph?"},
                    {"skill": "RAG", "question": "How do you handle hybrid BM25+vector reranking?"},
                ],
            },
        )
    )
    db.commit()
    db.refresh(job)
    return job, ledger_data


def test_tasks_13_and_18_story_bank_bandit_and_docx(db_and_client, tmp_path: Path) -> None:
    db, _, settings = db_and_client
    _, ledger = _seed_candidate_and_job(db, tmp_path)

    stories = extract_stories_from_ledger(db, ledger)
    assert len(stories) >= 3
    assert all(st.strength_score > 0 for st in stories)

    matches = match_stories_for_question(db, "How did Azure OpenAI RAG reduce latency?", top_k=2)
    assert len(matches) == 2
    assert "RAG" in str(matches[0]["star"]) or "Azure OpenAI" in str(matches[0]["star"])

    # Task 18: 3 variants generated per story + win-rate updated after >=5 uses
    picked = select_story_variant_bandit(db, stories[0].id, epsilon=0.0)
    assert picked is not None
    for _ in range(5):
        updated = record_variant_score(db, picked.id, 8.8)
    assert updated is not None and updated.uses == 5 and updated.avg_score == 8.8

    docx_path = export_story_bank_docx(db, settings.data_dir)
    assert docx_path.exists()


def test_tasks_11_12_and_17_mock_interview_voice_and_heatmap(db_and_client, tmp_path: Path) -> None:
    db, _, settings = db_and_client
    job, ledger = _seed_candidate_and_job(db, tmp_path)
    extract_stories_from_ledger(db, ledger)

    sess = start_mock_session(db, job_id=job.id)
    assert sess.status == "IN_PROGRESS"
    assert len(sess.turns_json) == 1

    # Turn 1: answer missing numbers/metrics -> triggers adaptive follow-up
    sess = submit_mock_turn(
        db,
        sess.id,
        answer_text="We built a retrieval service using embeddings and chunking in Azure.",
        audio_duration_sec=20.0,
        long_pauses=4,
        audio_bytes=b"RIFFdemo",
        audio_filename="turn1.wav",
        data_dir=settings.data_dir,
    )
    assert sess.state_json["followups_asked"] == 1
    assert sess.turns_json[-1]["is_followup"] is True
    assert Path(sess.audio_path).exists()
    metrics = db.execute(select(DeliveryMetric).where(DeliveryMetric.session_id == sess.id)).scalars().all()
    assert len(metrics) == 1
    assert metrics[0].long_pauses == 4

    # Follow-up answer + remaining 9 main questions (triggering >=3 adaptive follow-ups total)
    steps = 0
    while sess.status != "COMPLETED" and steps < 25:
        ans = (
            "Short vague answer um like basically without numbers."
            if steps < 4
            else "In Situation X, my Task was migrating 50 pipelines; Action: architected Delta Lake + Azure OpenAI cache with trade-offs; Result: latency dropped 42% and cost fell 30%."
        )
        sess = submit_mock_turn(
            db,
            sess.id,
            answer_text=ans,
            audio_duration_sec=25.0,
            long_pauses=0,
            data_dir=settings.data_dir,
        )
        steps += 1

    assert sess.status == "COMPLETED"
    assert sess.state_json["followups_asked"] >= 3
    assert sess.debrief_json.get("top_strengths")
    assert Path(sess.debrief_json["docx_path"]).exists()

    # Task 17: Weakness heatmap populated from TopicScore; weak topic <7.0 auto-creates flashcards
    heatmap = get_weakness_heatmap(db, days=30)
    assert len(heatmap) >= 1
    assert all(item["band"] in {"green", "yellow", "red"} for item in heatmap)
    flashcards = db.execute(select(Flashcard)).scalars().all()
    assert len(flashcards) >= 1


def test_tasks_14_15_16_19_and_20_learning_engine(db_and_client, tmp_path: Path) -> None:
    db, _, settings = db_and_client
    job, _ = _seed_candidate_and_job(db, tmp_path)

    # Task 14: Study pack + URL validation + DOCX
    pack = generate_study_pack(
        db=db,
        skill="RAG",
        data_dir=settings.data_dir,
        job_id=job.id,
        url_checker=lambda u: (True, 200),
    )
    assert Path(pack.docx_path).exists()
    assert len(pack.content_json["qa"]) == 5
    assert all(r["verified"] is True and r["http_status"] == 200 for r in pack.resources_json)

    # Task 15: Flashcards <= 60 words/side + SM-2 review
    cards = generate_flashcards_for_job(db, job.id)
    assert len(cards) >= 4
    for c in cards:
        assert len(c.front.split()) <= 60
        assert len(c.back.split()) <= 60
    due = get_due_flashcards(db, limit=15)
    assert len(due) >= 1
    reviewed = review_flashcard_sm2(db, due[0].id, "good")
    assert reviewed is not None and reviewed.reps == 1 and reviewed.interval == 1
    reviewed_2 = review_flashcard_sm2(db, due[0].id, "easy")
    assert reviewed_2 is not None and reviewed_2.reps == 2 and reviewed_2.interval == 6

    # Task 16: Company Playbook + unverified claim flag + DOCX
    pb = generate_company_playbook(
        db=db,
        company_name="ApexAI Labs",
        data_dir=settings.data_dir,
        job_id=job.id,
        url_checker=lambda u: (True, 200),
    )
    assert Path(pb.docx_path).exists()
    assert len(pb.playbook_json["personalized_gap_probes"]) >= 2
    assert any(c.get("flag") for c in pb.playbook_json["claims"])

    # Task 19: Daily AI Career Coach Briefing (<=5 bullets, <=150 words)
    db.add(TopicScore(topic="System Design", score=5.8, window="30d"))
    db.commit()
    brief = generate_daily_briefing(db, force=True)
    assert len(brief.brief_json["bullets"]) <= 5
    assert len(brief.brief_text.split()) <= 150
    assert "System Design" in brief.brief_text

    # Task 20: 12-Week Curriculum Roadmap + Skipped auto-rebalance + DOCX
    weeks = generate_curriculum_roadmap(
        db=db,
        data_dir=settings.data_dir,
        url_checker=lambda u: (True, 200),
    )
    assert len(weeks) == 12
    assert all(len(w.quiz_json) == 3 and w.cert_suggestion for w in weeks)
    rebalanced = update_curriculum_week(db, weeks[0].id, "Skipped")
    assert rebalanced[0].status == "Skipped"
    assert "[Rebalanced from Week 1]" in rebalanced[1].project

    cur_docx = export_curriculum_docx(db, settings.data_dir)
    assert cur_docx.exists()


def test_learning_api_endpoints_end_to_end(db_and_client, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.learning_engine_service.validate_url_status",
        lambda url: (True, 200),
    )
    db, tc, _ = db_and_client
    job, _ = _seed_candidate_and_job(db, tmp_path)
    headers = {"X-API-Key": "learning-secret-key"}

    assert tc.get("/api/v1/learning/briefing/today").status_code == 401

    r_brief = tc.get("/api/v1/learning/briefing/today", headers=headers)
    assert r_brief.status_code == 200
    assert len(r_brief.json()["brief"]["bullets"]) <= 5

    r_stories = tc.post("/api/v1/learning/stories/extract", headers=headers, json={})
    assert r_stories.status_code == 200
    stories = r_stories.json()
    assert len(stories) >= 3
    first_id = stories[0]["id"]
    var_id = stories[0]["variants"][0]["id"]

    assert tc.patch(
        f"/api/v1/learning/stories/{first_id}",
        headers=headers,
        json={"is_approved": True},
    ).status_code == 200
    assert tc.post(
        "/api/v1/learning/stories/match",
        headers=headers,
        json={"question": "Tell me about migrating SAS to Databricks", "top_k": 2},
    ).status_code == 200
    assert tc.post(
        f"/api/v1/learning/stories/{first_id}/variants/{var_id}/rate",
        headers=headers,
        json={"score": 9.1},
    ).status_code == 200
    assert tc.get("/api/v1/learning/stories/export.docx", headers=headers).status_code == 200

    r_int = tc.post("/api/v1/learning/interviews/start", headers=headers, json={"job_id": job.id})
    assert r_int.status_code == 200
    sess_id = r_int.json()["id"]
    assert tc.post(
        f"/api/v1/learning/interviews/{sess_id}/turn",
        headers=headers,
        json={"answer_text": "Led Azure OpenAI RAG rollout cutting latency 40% across 200 analysts."},
    ).status_code == 200
    assert tc.post(
        f"/api/v1/learning/interviews/{sess_id}/voice-turn",
        headers=headers,
        data={"answer_text": "Um basically we tuned Spark partitions saving 30% compute cost.", "audio_duration_sec": "18", "long_pauses": "1"},
        files={"audio_file": ("voice.webm", b"webm-bytes", "audio/webm")},
    ).status_code == 200

    assert tc.get("/api/v1/learning/heatmap", headers=headers).status_code == 200

    r_cards = tc.post("/api/v1/learning/flashcards/generate", headers=headers, json={"job_id": job.id})
    assert r_cards.status_code == 200
    due = tc.get("/api/v1/learning/flashcards/due", headers=headers).json()
    assert len(due) >= 1
    assert tc.post(
        f"/api/v1/learning/flashcards/{due[0]['id']}/review",
        headers=headers,
        json={"rating": "good"},
    ).status_code == 200

    r_cur = tc.post("/api/v1/learning/curriculum/generate", headers=headers)
    assert r_cur.status_code == 200
    assert len(r_cur.json()) == 12
    assert tc.get("/api/v1/learning/curriculum/export.docx", headers=headers).status_code == 200
