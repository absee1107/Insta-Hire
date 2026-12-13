"""Stage 6.5: Per-JD Interview Prep Questionnaire Generator (JSON + DOCX)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument

from app.agent.prompts.profile_templates import select_profile_template
from app.models import Company, Job
from app.services.llm_client import LLMClient
from app.utils.paths import non_overwriting_path, sanitize_segment


def build_interview_prep_data(
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    matched_skills: list[str],
    gaps: list[str],
    llm: LLMClient | None = None,
) -> dict[str, Any]:
    """Build a 7-section per-JD interview prep questionnaire driven by skills + gaps."""
    template = select_profile_template(job.title)
    exp_bullets = [
        str(b)
        for exp in ledger.get("experience", [])
        if isinstance(exp, dict)
        for b in exp.get("bullets", [])
    ]
    story_anchor = exp_bullets[0] if exp_bullets else "your verified concurrent project delivery"
    skills_pool = matched_skills or list(ledger.get("tools", []))[:5] or ["GenAI", "SQL", "Cloud"]

    if llm and llm.is_configured:
        prompt = (
            f"Generate a JSON interview prep guide for {job.title} at {company.name}.\n"
            f"Role archetype: {template.label}\n"
            f"Matched skills: {', '.join(skills_pool)}\n"
            f"Gap skills (no resume evidence): {', '.join(gaps) or 'None'}\n"
            f"Candidate bullets: {json.dumps(exp_bullets[:4])}\n"
            f"JD excerpt: {job.jd_text[:1500]}\n"
            "Return valid JSON only with keys: technical_questions (list of 10-12 {skill, question, resume_story}), "
            "system_design_questions (list of 3-5 strings), behavioral_questions (list of 5-6 strings), "
            "gap_drill_questions (list of {gap, question}), star_cheat_sheet (list of {gap, situation, task, action, result}), "
            "company_prep (dict with stack and focus_angles), questions_to_ask (list of 5 strings)."
        )
        raw = llm.generate("Return strictly valid JSON only without markdown fences.", prompt)
        if raw:
            cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict) and "technical_questions" in parsed:
                    parsed.setdefault("role_archetype", template.label)
                    return parsed
            except json.JSONDecodeError:
                pass

    # Deterministic role-aware fallback
    technical_questions: list[dict[str, str]] = []
    for idx, skill in enumerate(skills_pool):
        story = exp_bullets[idx % len(exp_bullets)] if exp_bullets else story_anchor
        technical_questions.append(
            {
                "skill": skill,
                "question": (
                    f"At {company.name}, how have you architected production workloads with {skill} "
                    f"to meet latency, cost, and governance targets?"
                ),
                "resume_story": story,
            }
        )
        technical_questions.append(
            {
                "skill": skill,
                "question": (
                    f"Walk through a failure mode or bottleneck you debugged in {skill} and how you measured the fix."
                ),
                "resume_story": story,
            }
        )
    while len(technical_questions) < 10:
        skill = skills_pool[len(technical_questions) % len(skills_pool)]
        technical_questions.append(
            {
                "skill": skill,
                "question": f"How do you test, monitor, and govern {skill} pipelines in regulated enterprise environments?",
                "resume_story": story_anchor,
            }
        )

    system_design_questions = [
        f"Design an end-to-end {template.label} platform for {company.name} focusing on {template.design_focus}.",
        f"How would you handle multi-region data governance, observability, and cost guardrails across {', '.join(skills_pool[:3])}?",
        "Design a fallback and evaluation harness when upstream model/data dependencies degrade in production.",
    ]

    behavioral_questions = [
        "You currently lead 2 concurrent projects — how do you balance architecture depth with delivery timelines across two teams?",
        "Describe a time you pushed back on a stakeholder request using data or engineering trade-offs.",
        "Tell me about a high-risk migration or AI rollout where requirements shifted mid-sprint.",
        "How do you mentor senior engineers/analysts while staying hands-on in critical design reviews?",
        "Describe a measurable outcome where your technical decision directly reduced operational cost or latency.",
    ]

    effective_gaps = gaps or ["Domain-specific compliance & scale constraints"]
    gap_drill_questions = [
        {
            "gap": g,
            "question": f"This JD asks for {g}, which is not listed explicitly on your resume — how does your existing {', '.join(skills_pool[:2])} experience transfer, and how would you ramp up in week 1?",
        }
        for g in effective_gaps[:5]
    ]

    star_cheat_sheet = [
        {
            "gap": g,
            "situation": f"[Describe an adjacent project requiring skills close to {g}]",
            "task": "[Clarify the measurable deliverable/SLA you owned]",
            "action": f"[Explain how you applied transferable fundamentals to bridge {g}]",
            "result": "[State quantified business impact from your Facts Ledger]",
        }
        for g in effective_gaps[:5]
    ]

    company_prep = {
        "stack": job.keywords_json or skills_pool,
        "focus_angles": [
            f"Align answers to {company.name}'s {job.title} scope ({template.focus_angle}).",
            f"Highlight concurrent leadership of 2 projects backed by {', '.join(skills_pool[:3])}.",
        ],
    }

    questions_to_ask = [
        f"What are the top 90-day outcomes {company.name} expects for this {job.title} role?",
        "How are model/data quality, cost governance, and business KPIs currently measured in production?",
        "How is the team structured between platform/data engineering, science, and product stakeholders?",
        "What is the biggest technical bottleneck on the roadmap over the next two quarters?",
        "What distinguishes a top performer in this role at the 6-month mark?",
    ]

    return {
        "role_archetype": template.label,
        "company": company.name,
        "job_title": job.title,
        "technical_questions": technical_questions[:15],
        "system_design_questions": system_design_questions,
        "behavioral_questions": behavioral_questions,
        "gap_drill_questions": gap_drill_questions,
        "star_cheat_sheet": star_cheat_sheet,
        "company_prep": company_prep,
        "questions_to_ask": questions_to_ask,
    }


def write_interview_prep_docx(
    job_folder: Path,
    company_name: str,
    job_title: str,
    prep_data: dict[str, Any],
) -> Path:
    """Render Stage 6.5 InterviewPrep_{Company}_{Role}.docx under InterviewPrep/."""
    prep_dir = job_folder / "InterviewPrep"
    prep_dir.mkdir(parents=True, exist_ok=True)
    slug = sanitize_segment(f"InterviewPrep_{company_name}_{job_title}", max_length=90)
    target = non_overwriting_path(prep_dir / f"{slug}.docx")

    doc = DocxDocument()
    doc.add_heading(f"Interview Prep: {company_name} — {job_title}", level=1)
    doc.add_paragraph(f"Role Archetype: {prep_data.get('role_archetype', '')}")

    doc.add_heading("1. Role-Specific Technical Questions", level=2)
    for idx, q in enumerate(prep_data.get("technical_questions", []), start=1):
        p = doc.add_paragraph()
        p.add_run(f"Q{idx} [{q.get('skill', '')}]: ").bold = True
        p.add_run(str(q.get("question", "")))
        doc.add_paragraph(f"Resume Story Anchor: {q.get('resume_story', '')}", style="List Bullet")

    doc.add_heading("2. System Design & Architecture Questions", level=2)
    for q in prep_data.get("system_design_questions", []):
        doc.add_paragraph(str(q), style="List Bullet")

    doc.add_heading("3. Behavioral Questions (Concurrent Project Leadership)", level=2)
    for q in prep_data.get("behavioral_questions", []):
        doc.add_paragraph(str(q), style="List Bullet")

    doc.add_heading("4. Gap-Drill Questions", level=2)
    for item in prep_data.get("gap_drill_questions", []):
        p = doc.add_paragraph()
        p.add_run(f"[{item.get('gap', '')}] ").bold = True
        p.add_run(str(item.get("question", "")))

    doc.add_heading("5. STAR-Prep Cheat Sheet", level=2)
    for star in prep_data.get("star_cheat_sheet", []):
        p = doc.add_paragraph()
        p.add_run(f"Gap Skill: {star.get('gap', '')}").bold = True
        for k in ("situation", "task", "action", "result"):
            doc.add_paragraph(f"{k.upper()}: {star.get(k, '')}", style="List Bullet")

    doc.add_heading("6. Company-Specific Prep", level=2)
    comp_prep = prep_data.get("company_prep", {})
    doc.add_paragraph(f"Detected Stack: {', '.join(comp_prep.get('stack', []))}")
    for angle in comp_prep.get("focus_angles", []):
        doc.add_paragraph(str(angle), style="List Bullet")

    doc.add_heading("7. Questions to Ask the Interviewer", level=2)
    for q in prep_data.get("questions_to_ask", []):
        doc.add_paragraph(str(q), style="List Bullet")

    doc.save(str(target))
    return target
