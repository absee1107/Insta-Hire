"""Tests for Task 33: AI Interview Trainer, Syllabus DOCX, Practice Upload & Document Reviewer."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base
from app.main import create_app


def test_task33_teach_generate_download_and_guide(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": test_settings.api_key.get_secret_value()}

    with TestClient(app) as tc:
        guide = tc.get("/api/v1/training/guide", headers=headers)
        assert guide.status_code == 200
        assert len(guide.json()["phases"]) >= 5

        created = tc.post(
            "/api/v1/training/teach",
            headers=headers,
            json={"topic": "RAG Evaluation", "role": "GenAI Solution Architect", "skill_level": "advanced"},
        )
        assert created.status_code == 201
        pack = created.json()
        assert pack["topic"] == "RAG Evaluation"
        assert len(pack["content"]["qa_list"]) >= 6
        assert len(pack["resources"]) >= 3
        assert len(pack["content"]["infographic_steps"]) >= 5
        assert len(pack["content"]["examples"]) >= 2

        dl_syl = tc.get(f"/api/v1/training/download/{pack['id']}/syllabus", headers=headers)
        assert dl_syl.status_code == 200 and len(dl_syl.content) > 1000
        dl_prac = tc.get(f"/api/v1/training/download/{pack['id']}/practice", headers=headers)
        assert dl_prac.status_code == 200 and len(dl_prac.content) > 1000

        listed = tc.get("/api/v1/training/syllabus", headers=headers)
        assert listed.status_code == 200 and len(listed.json()) == 1


def test_task33_upload_code_doc_and_empty_manual_review(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": test_settings.api_key.get_secret_value()}

    with TestClient(app) as tc:
        py_code = 'def add(a, b):\n    """Sum two numbers."""\n    try:\n        return a + b\n    except TypeError:\n        return 0\n'
        rev = tc.post(
            "/api/v1/training/upload-review",
            headers=headers,
            files={"file": ("solution.py", py_code.encode("utf-8"), "text/x-python")},
            data={"review_type": "code_review", "topic": "python"},
        )
        assert rev.status_code == 201
        rj = rev.json()
        assert rj["status"] == "REVIEWED"
        assert rj["score"] >= 70

        dl = tc.get(f"/api/v1/training/reviews/{rj['id']}/download", headers=headers)
        assert dl.status_code == 200 and len(dl.content) > 1000

        # Empty/tiny upload flags Needs_Manual_Review instead of crashing
        tiny = tc.post(
            "/api/v1/training/upload-review",
            headers=headers,
            files={"file": ("empty.txt", b"hi", "text/plain")},
            data={"review_type": "code_review"},
        )
        assert tiny.status_code == 201
        assert tiny.json()["status"] == "Needs_Manual_Review"

        # Notebook upload parses cleanly
        nb = json.dumps({"cells": [{"cell_type": "code", "source": ["x = 1\n", "print(x)\n", "y = x + 2\n"]}]})
        nb_rev = tc.post(
            "/api/v1/training/upload-review",
            headers=headers,
            files={"file": ("lab.ipynb", nb.encode("utf-8"), "application/json")},
            data={"review_type": "code_review"},
        )
        assert nb_rev.status_code == 201
        assert nb_rev.json()["status"] == "REVIEWED"

        # Unsupported extension returns 400 cleanly
        bad = tc.post(
            "/api/v1/training/upload-review",
            headers=headers,
            files={"file": ("malware.exe", b"mz", "application/octet-stream")},
        )
        assert bad.status_code == 400
