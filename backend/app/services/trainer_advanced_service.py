"""Task 34: Adaptive Mastery Path, Hands-On Labs, Socratic Tutor, Interviewer Modes & Written Answer Grader."""

from __future__ import annotations

import ast
import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LearnerState, SkillGraphNode
from app.utils.time_ist import utc_now_iso

DEFAULT_SKILLS_GRAPH: list[tuple[str, list[str], str]] = [
    ("SQL", [], "data"),
    ("Python", [], "engineering"),
    ("LLM Basics", [], "genai"),
    ("Tokenization", ["LLM Basics"], "genai"),
    ("Prompt Engineering", ["LLM Basics"], "genai"),
    ("RAG", ["LLM Basics", "Tokenization"], "genai"),
    ("Databricks", ["SQL", "Python"], "cloud"),
    ("Azure OpenAI", ["Prompt Engineering", "RAG"], "cloud"),
    ("GCP Vertex AI", ["LLM Basics", "RAG"], "cloud"),
    ("MLOps", ["Python", "Databricks"], "engineering"),
    ("Power BI", ["SQL"], "analytics"),
    ("Delivery Management", [], "leadership"),
]

INTERVIEWER_MODES: dict[str, dict[str, Any]] = {
    "Strict Technical": {
        "description": "Deep technical rigor, edge cases, exact complexity and failure modes.",
        "prompt_prefix": "Be precise and technically rigorous. ",
        "weights": {"accuracy": 0.35, "completeness": 0.2, "structure": 0.15, "evidence": 0.15, "clarity": 0.15},
    },
    "Friendly Peer": {
        "description": "Collaborative whiteboard style exploring design trade-offs together.",
        "prompt_prefix": "Walk me through how you'd collaborate on: ",
        "weights": {"accuracy": 0.2, "completeness": 0.2, "structure": 0.2, "evidence": 0.15, "clarity": 0.25},
    },
    "Executive Panel": {
        "description": "Business ROI, FinOps cost, risk governance, and stakeholder alignment.",
        "prompt_prefix": "Frame this for VP/CXO stakeholders — cost, risk, and ROI: ",
        "weights": {"accuracy": 0.15, "completeness": 0.2, "structure": 0.2, "evidence": 0.25, "clarity": 0.2},
    },
    "Rapid-Fire": {
        "description": "Short, high-pressure answers focused on crisp clarity under time limits.",
        "prompt_prefix": "In 60 seconds or less, answer concisely: ",
        "weights": {"accuracy": 0.25, "completeness": 0.1, "structure": 0.2, "evidence": 0.1, "clarity": 0.35},
    },
    "Case-Study": {
        "description": "End-to-end architecture scenario from raw problem to production KPIs.",
        "prompt_prefix": "Design an end-to-end production solution for: ",
        "weights": {"accuracy": 0.2, "completeness": 0.25, "structure": 0.25, "evidence": 0.2, "clarity": 0.1},
    },
}


def ensure_skills_graph_seeded(db: Session) -> list[SkillGraphNode]:
    existing = db.execute(select(SkillGraphNode)).scalars().all()
    if not existing:
        for skill, prereqs, cat in DEFAULT_SKILLS_GRAPH:
            db.add(SkillGraphNode(skill=skill, prereqs=json.dumps(prereqs), category=cat))
        db.commit()
        existing = db.execute(select(SkillGraphNode)).scalars().all()
    return existing


def get_mastery_map(db: Session, user_id: str) -> dict[str, LearnerState]:
    rows = db.execute(select(LearnerState).where(LearnerState.user_id == user_id)).scalars().all()
    return {r.skill: r for r in rows}


def plan_next_mastery_skill(
    db: Session,
    user_id: str,
    target_skills: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministic planner: lowest mastery skill whose prerequisites all have mastery >= 70."""
    nodes = ensure_skills_graph_seeded(db)
    mastery_map = get_mastery_map(db, user_id)
    target_set = {s.strip().lower() for s in (target_skills or []) if s.strip()}

    eligible: list[tuple[float, str, str]] = []
    blocked: list[dict[str, Any]] = []
    board: list[dict[str, Any]] = []

    for node in nodes:
        prereqs = json.loads(node.prereqs or "[]")
        m_val = float(mastery_map[node.skill].mastery) if node.skill in mastery_map else 0.0
        unmet = [
            p for p in prereqs
            if (float(mastery_map[p].mastery) if p in mastery_map else 0.0) < 70.0
        ]
        status = "Mastered" if m_val >= 85.0 else ("Blocked" if unmet else "Ready")
        board.append(
            {
                "skill": node.skill,
                "category": node.category,
                "prereqs": prereqs,
                "mastery": round(m_val, 1),
                "status": status,
                "unmet_prereqs": unmet,
                "last_tested": mastery_map[node.skill].last_tested if node.skill in mastery_map else None,
            }
        )
        if target_set and node.skill.lower() not in target_set:
            continue
        if m_val >= 85.0:
            continue
        if unmet:
            blocked.append({"skill": node.skill, "unmet_prereqs": unmet})
        else:
            eligible.append((m_val, node.skill, node.category))

    eligible.sort(key=lambda t: (t[0], t[1]))
    next_skill = eligible[0][1] if eligible else None
    diagnostic_quiz = build_diagnostic_quiz(next_skill) if next_skill else []
    return {
        "next_skill": next_skill,
        "next_mastery": eligible[0][0] if eligible else None,
        "blocked": blocked,
        "board": sorted(board, key=lambda b: (b["category"], b["skill"])),
        "diagnostic_quiz": diagnostic_quiz,
    }


def build_diagnostic_quiz(skill: str) -> list[dict[str, Any]]:
    return [
        {
            "id": 1,
            "question": f"What is the primary production purpose of {skill}?",
            "options": [
                f"Solving a well-defined architectural/business problem with measurable KPIs using {skill}",
                "Replacing all monitoring and testing",
                "Eliminating schema validation",
                "Storing plaintext secrets",
            ],
            "answer_index": 0,
        },
        {
            "id": 2,
            "question": f"Which guardrail matters most before deploying {skill} to production?",
            "options": [
                "Skip retries and timeouts",
                "Input validation, least-privilege access, observability, and fallback handling",
                "Auto-execute unverified actions",
                "Ignore latency budgets",
            ],
            "answer_index": 1,
        },
        {
            "id": 3,
            "question": f"How should an architect evaluate {skill} trade-offs?",
            "options": [
                "Pick the newest buzzword regardless of cost",
                "Compare accuracy, p95 latency, unit cost, and maintainability",
                "Only look at demo speed",
                "Avoid baseline benchmarks",
            ],
            "answer_index": 1,
        },
        {
            "id": 4,
            "question": f"What indicates a strong interview answer about {skill}?",
            "options": [
                "Inventing fake project numbers",
                "Vague theory without constraints",
                "Concrete architecture, failure modes, and honest verified examples",
                "Ignoring trade-offs",
            ],
            "answer_index": 2,
        },
        {
            "id": 5,
            "question": f"When should you scale or optimize {skill}?",
            "options": [
                "When measured profiling/telemetry shows a bottleneck or cost driver",
                "Before defining requirements",
                "By removing audit logs",
                "Never measure token/compute usage",
            ],
            "answer_index": 0,
        },
    ]


def apply_mastery_quiz_result(db: Session, user_id: str, skill: str, answers: list[int]) -> dict[str, Any]:
    """Update mastery: +20 per correct, -5 per wrong, bounded [0, 100]. >= 85 -> Mastered."""
    quiz = build_diagnostic_quiz(skill)
    correct = 0
    wrong = 0
    for idx, q in enumerate(quiz):
        if idx < len(answers) and answers[idx] == q["answer_index"]:
            correct += 1
        else:
            wrong += 1

    row = db.execute(
        select(LearnerState).where(LearnerState.user_id == user_id, LearnerState.skill == skill).limit(1)
    ).scalar_one_or_none()
    if row is None:
        row = LearnerState(user_id=user_id, skill=skill, mastery=0.0, confidence=0.5)
        db.add(row)

    delta = (correct * 20.0) - (wrong * 5.0)
    row.mastery = max(0.0, min(100.0, round(float(row.mastery) + delta, 1)))
    row.confidence = round(correct / len(quiz), 2)
    row.last_tested = utc_now_iso()
    db.commit()
    db.refresh(row)

    return {
        "skill": skill,
        "correct": correct,
        "wrong": wrong,
        "delta": delta,
        "mastery": row.mastery,
        "status": "Mastered" if row.mastery >= 85.0 else "In Progress",
        "last_tested": row.last_tested,
    }


def generate_lab_spec(skill: str) -> dict[str, Any]:
    """Produce a runnable mini-lab for SQL, Python, Tokenization, or Architecture."""
    low = skill.lower()
    if "sql" in low or "power bi" in low or "databricks" in low:
        return {
            "title": f"{skill} Hands-On Lab: Top-3 Salaries per Department",
            "language": "sql",
            "task_description": (
                "Write a warehouse-safe SQL query returning the top 3 earners per department "
                "using a window function (no SELECT *)."
            ),
            "starter_code": (
                "WITH ranked AS (\n"
                "  SELECT employee_id, department, salary,\n"
                "         -- TODO: add DENSE_RANK() window function\n"
                "  FROM employees\n"
                ")\n"
                "SELECT employee_id, department, salary\n"
                "FROM ranked\n"
                "WHERE rnk <= 3;"
            ),
            "tests": [
                {"name": "Uses window function", "pattern": r"(dense_rank|row_number|rank)\s*\(\s*\)\s*over", "points": 40},
                {"name": "Partitions by department", "pattern": r"partition\s+by\s+department", "points": 25},
                {"name": "Orders by salary DESC", "pattern": r"order\s+by\s+salary\s+desc", "points": 20},
                {"name": "Avoids SELECT *", "anti_pattern": r"select\s+\*", "points": 15},
            ],
            "rubric": ["Correct window function", "Proper partitioning & ordering", "No SELECT *"],
        }

    return {
        "title": f"{skill} Hands-On Lab: Safe Input Guardrail & Token Counter",
        "language": "python",
        "task_description": (
            f"Implement a clean Python function demonstrating {skill} with validation, "
            "try/except error handling, docstring, and structured return dict."
        ),
        "starter_code": (
            f"def run_{re.sub(r'[^a-z0-9]+', '_', low).strip('_') or 'task'}(text: str) -> dict:\n"
            "    \"\"\"Validate input and return a structured result dict.\"\"\"\n"
            "    # TODO: check empty text, handle errors, return status + result\n"
            "    return {}\n"
        ),
        "tests": [
            {"name": "Defines a function", "pattern": r"\bdef\s+\w+\s*\(", "points": 25},
            {"name": "Validates input", "pattern": r"\bif\s+not\s+|\braise\s+ValueError", "points": 25},
            {"name": "Handles exceptions", "pattern": r"\btry\s*:[\s\S]*\bexcept\b", "points": 25},
            {"name": "Returns structured dict", "pattern": r"\breturn\s+\{", "points": 25},
        ],
        "rubric": ["Valid Python syntax", "Input validation", "Error handling", "Structured output"],
    }


def grade_lab_submission(language: str, submitted_text: str, tests: list[dict[str, Any]]) -> tuple[float, str, dict[str, Any]]:
    clean = submitted_text.strip()
    if len(clean) < 10:
        return 0.0, "Needs_Manual_Review", {"passed": [], "failed": ["Submission too short (<10 chars)."], "summary": "Insufficient submission."}

    syntax_ok = True
    syntax_msg = ""
    if language == "python":
        try:
            ast.parse(clean)
        except SyntaxError as exc:
            syntax_ok = False
            syntax_msg = f"SyntaxError line {exc.lineno}: {exc.msg}"

    passed: list[str] = []
    failed: list[str] = []
    score = 0.0
    for t in tests:
        pts = float(t.get("points", 20))
        if "pattern" in t:
            if re.search(t["pattern"], clean, flags=re.IGNORECASE):
                passed.append(f"{t['name']} (+{int(pts)})")
                score += pts
            else:
                failed.append(f"Missing: {t['name']}")
        elif "anti_pattern" in t:
            if not re.search(t["anti_pattern"], clean, flags=re.IGNORECASE):
                passed.append(f"{t['name']} (+{int(pts)})")
                score += pts
            else:
                failed.append(f"Violation: {t['name']}")

    if not syntax_ok:
        failed.insert(0, syntax_msg)
        score = max(0.0, score - 25.0)

    final = max(0.0, min(100.0, round(score, 1)))
    return final, "GRADED", {
        "syntax_ok": syntax_ok,
        "passed": passed,
        "failed": failed,
        "summary": f"Passed {len(passed)}/{len(tests)} automated checks — Score: {final}/100.",
    }


def next_socratic_turn(topic: str, existing_turns: list[dict[str, Any]], user_answer: str) -> dict[str, Any]:
    """Question-first Socratic tutor (max 5 turns before revealing full synthesis)."""
    turn_idx = len(existing_turns)
    prompts = [
        f"Before I explain {topic}, what concrete problem or bottleneck do you think {topic} tries to solve in production?",
        f"Good start! *Why* would a simpler rule-based or baseline approach break down here when scaling {topic}?",
        f"Think about reliability: if {topic} fails, times out, or returns bad output, what guardrail or fallback should trigger?",
        f"How would you *prove* to leadership that your {topic} design actually worked (which KPIs/costs)?",
    ]
    if user_answer.strip():
        existing_turns.append({"role": "user", "text": user_answer.strip(), "ts": utc_now_iso()})
        turn_idx = len(existing_turns)

    user_turns_count = sum(1 for t in existing_turns if t.get("role") == "user")
    if user_turns_count >= 4:
        summary = (
            f"Socratic Synthesis for {topic}: Strong answers connect (1) the exact bottleneck, "
            "(2) why simpler baselines fall short, (3) explicit validation/fallback guardrails, "
            "and (4) measurable latency, quality, and cost KPIs. Review your own turns above and "
            "add any missing trade-off to your flashcards."
        )
        existing_turns.append({"role": "tutor", "text": summary, "ts": utc_now_iso()})
        return {"turns": existing_turns, "completed": True, "summary": summary}

    q = prompts[min(user_turns_count, len(prompts) - 1)]
    existing_turns.append({"role": "tutor", "text": q, "ts": utc_now_iso()})
    return {"turns": existing_turns, "completed": False, "summary": ""}


def grade_written_answer(question: str, answer: str, interviewer_mode: str = "Strict Technical") -> tuple[float, str, dict[str, Any]]:
    """Rubric-based written answer grader citing actual weak sentences from user text."""
    clean = answer.strip()
    if len(clean.split()) < 12:
        return 0.0, "Needs_Manual_Review", {
            "summary": "Answer is too short (< 12 words) to score reliably.",
            "rubric": {},
            "weak_sentences": [clean] if clean else [],
            "model_answer": "Aim for 4–6 sentences covering Problem, Architecture/Steps, Trade-offs, Guardrails, and measurable Outcome.",
        }

    mode_cfg = INTERVIEWER_MODES.get(interviewer_mode, INTERVIEWER_MODES["Strict Technical"])
    weights = mode_cfg["weights"]
    low = clean.lower()

    words = len(clean.split())
    accuracy = 70.0 + (15.0 if any(k in low for k in ("architecture", "latency", "cost", "token", "sql", "index", "cache", "retry", "guardrail", "eval", "schema", "pipeline")) else 0.0)
    completeness = min(95.0, 45.0 + words * 0.7)
    structure = 85.0 if ("\n" in clean or any(k in low for k in ("first", "second", "finally", "1.", "2.", "because", "therefore"))) else 62.0
    evidence = 88.0 if re.search(r"\d+%|\d+x|\$\d+|\d+\s*(ms|sec|s|hrs|days|weeks|users|projects|tokens|gb|tb)", low) else 52.0
    clarity = 86.0 if 40 <= words <= 260 else 65.0

    subscores = {
        "accuracy": round(min(100.0, accuracy), 1),
        "completeness": round(min(100.0, completeness), 1),
        "structure": round(min(100.0, structure), 1),
        "evidence": round(min(100.0, evidence), 1),
        "clarity": round(min(100.0, clarity), 1),
    }
    weighted = round(sum(subscores[k] * weights[k] for k in subscores), 1)

    weak_sentences: list[str] = []
    for sent in re.split(r"(?<=[.!?])\s+", clean):
        if len(sent.split()) > 35 or any(v in sent.lower() for v in ("stuff", "things", "somehow", "maybe", "kind of", "basically")):
            weak_sentences.append(sent[:200])
            if len(weak_sentences) >= 3:
                break

    if evidence < 60:
        weak_sentences.append("Missing concrete metrics/numbers (e.g., latency, %, cost, scale) — add only verified facts.")

    return weighted, "GRADED", {
        "mode": interviewer_mode,
        "summary": f"Scored {weighted}/100 under '{interviewer_mode}' rubric.",
        "rubric": subscores,
        "weights": weights,
        "weak_sentences": weak_sentences,
        "model_answer": (
            f"Model structure for '{question}': (1) Frame the constraint/bottleneck, "
            "(2) Walk through architecture & key trade-offs, (3) Specify guardrails/fallbacks, "
            "(4) Quantify verified impact (cost, latency, accuracy)."
        ),
    }
