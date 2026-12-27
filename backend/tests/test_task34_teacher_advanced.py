"""Tests for Task 34: Mastery Path, Labs, Socratic Tutor, Interviewer Modes & Written Answer Grader."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base
from app.main import create_app


def test_task34_mastery_labs_socratic_modes_written(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": test_settings.api_key.get_secret_value()}

    with TestClient(app) as tc:
        # F1: Adaptive Mastery Path
        plan = tc.get("/api/v1/training/advanced/mastery", headers=headers)
        assert plan.status_code == 200
        next_skill = plan.json()["next_skill"]
        assert next_skill is not None
        quiz = plan.json()["diagnostic_quiz"]
        assert len(quiz) == 5

        all_correct = [q["answer_index"] for q in quiz]
        res = tc.post(
            "/api/v1/training/advanced/mastery/quiz",
            headers=headers,
            json={"skill": next_skill, "answers": all_correct},
        )
        assert res.status_code == 200
        assert res.json()["mastery"] == 100.0
        assert res.json()["status"] == "Mastered"

        # F2: Hands-On Lab Sandbox
        lab = tc.post("/api/v1/training/advanced/labs", headers=headers, json={"skill": "SQL"})
        assert lab.status_code == 201
        lab_id = lab.json()["id"]
        sql_ok = (
            "WITH r AS (SELECT emp, department, salary, "
            "DENSE_RANK() OVER (PARTITION BY department ORDER BY salary DESC) AS rnk FROM employees) "
            "SELECT emp, department, salary FROM r WHERE rnk <= 3;"
        )
        graded = tc.post(
            f"/api/v1/training/advanced/labs/{lab_id}/submit",
            headers=headers,
            json={"submitted_text": sql_ok},
        )
        assert graded.status_code == 200
        assert graded.json()["score"] == 100.0

        # F6: Socratic Tutor (question-first, 4 user turns -> summary)
        s0 = tc.post("/api/v1/training/advanced/socratic/start", headers=headers, json={"topic": "RAG"})
        assert s0.status_code == 201
        sid = s0.json()["id"]
        for i in range(4):
            sr = tc.post(
                f"/api/v1/training/advanced/socratic/{sid}/turn",
                headers=headers,
                json={"answer": f"Thoughtful reasoning step {i} about retrieval grounding."},
            )
            assert sr.status_code == 200
        assert sr.json()["completed"] is True
        assert "Socratic Synthesis" in sr.json()["summary"]

        # F7: Interviewer modes
        modes = tc.get("/api/v1/training/advanced/modes", headers=headers)
        assert modes.status_code == 200
        assert len(modes.json()["modes"]) == 5

        # F8: Written Answer Grader
        wa = tc.post(
            "/api/v1/training/advanced/written-answers",
            headers=headers,
            json={
                "question": "Explain RAG architecture",
                "answer": (
                    "First, we ingest documents and chunk them by token count with 15% overlap to keep latency low. "
                    "Second, we store embeddings and run hybrid retrieval with guardrails and retries. "
                    "Finally, we evaluate grounding accuracy and cut cost by 40% using caching."
                ),
                "interviewer_mode": "Executive Panel",
            },
        )
        assert wa.status_code == 201
        assert wa.json()["score"] >= 70

        # Short answer flags Needs_Manual_Review
        short = tc.post(
            "/api/v1/training/advanced/written-answers",
            headers=headers,
            json={"question": "Explain RAG", "answer": "It retrieves docs."},
        )
        assert short.status_code == 201
        assert short.json()["status"] == "Needs_Manual_Review"
