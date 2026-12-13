"""Tasks 14, 15, 16, 17, 19, & 20: Learning Engine, Spaced Repetition, Playbooks, Daily Coach, & 12-Week Roadmap."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import httpx
from docx import Document as DocxDocument
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Application,
    ApplicationStatus,
    Company,
    CompanyBrief,
    CompanyPlaybook,
    CurriculumWeek,
    DailyBriefing,
    Flashcard,
    InterviewSession,
    Job,
    JobScore,
    SalaryBenchmark,
    SkillGap,
    StudyPack,
    TopicScore,
    WeeklyInsight,
)
from app.services.llm_client import LLMClient
from app.utils.paths import non_overwriting_path, sanitize_segment
from app.utils.time_ist import to_ist, utc_now, utc_now_iso

UrlChecker = Callable[[str], tuple[bool, int | None]]

_OFFICIAL_DOCS_MAP: list[tuple[str, str, str]] = [
    ("rag", "LangChain RAG & Retrieval Docs", "https://python.langchain.com/docs/tutorials/rag/"),
    ("langchain", "LangChain Official Documentation", "https://python.langchain.com/docs/introduction/"),
    ("azure", "Microsoft Learn — Azure OpenAI Service", "https://learn.microsoft.com/en-us/azure/ai-services/openai/"),
    ("openai", "OpenAI Platform Documentation", "https://platform.openai.com/docs/overview"),
    ("databricks", "Databricks Official Documentation", "https://docs.databricks.com/en/index.html"),
    ("delta", "Delta Lake Documentation", "https://docs.delta.io/latest/index.html"),
    ("mlflow", "MLflow Documentation", "https://mlflow.org/docs/latest/index.html"),
    ("gcp", "Google Cloud Vertex AI Documentation", "https://cloud.google.com/vertex-ai/docs"),
    ("vertex", "Google Cloud Vertex AI Generative AI", "https://cloud.google.com/vertex-ai/generative-ai/docs/learn/overview"),
    ("bigquery", "Google Cloud BigQuery Documentation", "https://cloud.google.com/bigquery/docs"),
    ("kubernetes", "Kubernetes Official Documentation", "https://kubernetes.io/docs/home/"),
    ("spark", "Apache Spark Official Documentation", "https://spark.apache.org/docs/latest/"),
    ("sql", "PostgreSQL SQL Documentation", "https://www.postgresql.org/docs/current/"),
    ("power bi", "Microsoft Power BI Documentation", "https://learn.microsoft.com/en-us/power-bi/"),
    ("llm", "Anthropic & Prompt Engineering Guide", "https://www.promptingguide.ai/"),
]

_CURRICULUM_BACKBONE: list[tuple[str, str, str]] = [
    ("LLM & GenAI Foundations", "Build a benchmark prompt + structured-output pipeline with deterministic JSON validation.", "Google Cloud Generative AI Leader"),
    ("Embeddings & Semantic Search", "Index 50 technical PDFs into a hybrid vector+BM25 store and measure Recall@5.", "Databricks Certified Generative AI Engineer Associate"),
    ("Production RAG Architecture", "Build RAG over 10 PDFs with chunking, reranking, citation grounding, and hallucination checks.", "Microsoft Certified: Azure AI Engineer Associate"),
    ("Agentic Workflows & Tool Calling", "Implement a stateful multi-step agent with tool schemas, retries, and critic self-correction.", "Microsoft Certified: Azure AI Engineer Associate"),
    ("Databricks & Lakehouse Engineering", "Design a Bronze-Silver-Gold Delta Lake pipeline with Unity Catalog governance and Spark tuning.", "Databricks Certified Data Engineer Professional"),
    ("MLOps, LLMOps & Evaluation", "Automate offline LLM-as-a-judge evaluation + CI regression gates in MLflow.", "Databricks Certified Machine Learning Professional"),
    ("Cloud AI Platforms (Azure & GCP)", "Deploy a dual-cloud inference endpoint comparison across Vertex AI and Azure OpenAI.", "Google Cloud Professional Machine Learning Engineer"),
    ("Data Modeling, SQL & Warehousing", "Optimize slow analytical SQL queries with partitioning, clustering, and materialized views.", "Google Cloud Professional Data Engineer"),
    ("Enterprise Analytics & BI Storytelling", "Deliver an executive Power BI / Alteryx KPI cockpit with automated anomaly alerts.", "Microsoft Certified: Power BI Data Analyst Associate"),
    ("System Design for High-Scale AI", "Architect a multi-tenant AI gateway with rate limiting, semantic caching, and failover.", "AWS / Azure Solutions Architect Associate"),
    ("AI Security, Governance & Compliance", "Implement PII redaction, prompt-injection guards, and audit logging on a live API.", "ISO/NIST AI Risk Management Framework Primer"),
    ("Executive Architecture & Mock Capstone", "Complete 2 timed mock architecture & behavioral interviews and refine top STAR stories.", "Executive Architecture Capstone"),
]


def validate_url_status(url: str) -> tuple[bool, int | None]:
    """Perform an HTTP HEAD (with GET fallback) to check whether a cited resource returns 200 OK."""
    try:
        with httpx.Client(timeout=3.0, follow_redirects=True) as client:
            resp = client.head(url)
            if resp.status_code == 405:
                resp = client.get(url)
            return (resp.status_code == 200, resp.status_code)
    except Exception:
        return (False, None)


def _trim_words(text: str, max_words: int = 60) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text.strip()
    return " ".join(words[:max_words]).rstrip(".,;:") + "..."


def _curated_resources_for_skill(skill: str) -> list[dict[str, str]]:
    lowered = skill.lower()
    picks: list[dict[str, str]] = []
    for key, title, url in _OFFICIAL_DOCS_MAP:
        if key in lowered or lowered in key:
            picks.append({"title": title, "url": url})
    defaults = [
        {"title": "Microsoft Learn — AI & Cloud Architecture", "url": "https://learn.microsoft.com/en-us/azure/architecture/"},
        {"title": "Google Cloud Architecture Center — AI & ML", "url": "https://cloud.google.com/architecture/ai-ml"},
        {"title": "Databricks Lakehouse & GenAI Guides", "url": "https://docs.databricks.com/en/generative-ai/generative-ai.html"},
    ]
    seen_urls = {p["url"] for p in picks}
    for d in defaults:
        if len(picks) >= 3:
            break
        if d["url"] not in seen_urls:
            picks.append(d)
            seen_urls.add(d["url"])
    return picks[:3]


def _default_study_pack_payload(skill: str) -> dict[str, Any]:
    primer = (
        f"{skill} is a core capability frequently requested across senior GenAI, Data Architecture, and "
        f"Analytics Lead roles in India. In production environments, interviewers evaluate whether you understand "
        f"not just the surface APIs of {skill}, but its failure modes, latency/cost trade-offs, security boundaries, "
        f"and operational observability. A principal-level mental model connects {skill} directly to business SLAs: "
        f"data freshness, deterministic quality gates, reproducible deployments, and measurable ROI. "
        f"Focus on explaining: (1) when to adopt {skill} versus simpler heuristics, (2) how data flows cleanly "
        f"through ingestion, transformation, evaluation, and serving, and (3) how you monitor drift, regressions, "
        f"and unit economics in live enterprise workloads across Azure, GCP, or Databricks."
    )
    patterns = [
        f"Pattern 1 — Enterprise Pipeline with {skill} + Azure OpenAI: Decouple ingestion, validation, and async serving with strict schema checks.",
        f"Pattern 2 — Hybrid Lakehouse & {skill} on Databricks + GCP: Combine batch backfill in Delta/BigQuery with low-latency incremental updates.",
        f"Pattern 3 — Guarded Evaluation Loop for {skill}: Gate production rollouts with automated golden datasets, regression thresholds, and audit trails.",
    ]
    qa = [
        {
            "question": f"How do you decide when {skill} is genuinely needed versus over-engineering?",
            "answer": f"Start from the latency, accuracy, and maintenance budget. Prototype a baseline heuristic first, then adopt {skill} when measurable quality or scale targets require it.",
        },
        {
            "question": f"What are the top 3 production failure modes you monitor in {skill}?",
            "answer": "Silent data/schema drift, tail-latency spikes under concurrent load, and unmonitored cost growth or quality regressions without golden-set alerts.",
        },
        {
            "question": f"How would you integrate {skill} into an existing Azure or GCP enterprise stack?",
            "answer": "Use managed identity/IAM for auth, VPC/private endpoints for data governance, and modular service boundaries so components stay replaceable.",
        },
        {
            "question": f"How do you test and validate changes to a {skill} workflow before deploying?",
            "answer": "Run deterministic unit tests on transformations, replay a versioned evaluation suite against expected metrics, and roll out behind canary traffic.",
        },
        {
            "question": f"How do you explain the business ROI of investing in {skill} to executive stakeholders?",
            "answer": "Tie technical metrics directly to cycle-time reduction, manual effort saved, error rate drop, or SLA compliance.",
        },
    ]
    mini_exercise = (
        f"1-Hour Hands-On Lab: Build a minimal runnable prototype applying {skill} on 10 sample technical documents or records. "
        f"Write an evaluation script asserting expected outputs, latency <2s, and zero schema errors, and document 3 trade-offs in a README."
    )
    return {
        "primer": primer,
        "patterns": patterns,
        "qa": qa,
        "mini_exercise": mini_exercise,
    }


def _llm_json(llm: LLMClient | None, system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
    if not (llm and llm.is_configured):
        return None
    raw = llm.generate(system_prompt, user_prompt)
    if not raw:
        return None
    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except (json.JSONDecodeError, ValueError, TypeError):
        return None


def generate_study_pack(
    db: Session,
    skill: str,
    data_dir: Path,
    job_id: int | None = None,
    llm: LLMClient | None = None,
    url_checker: UrlChecker | None = None,
) -> StudyPack:
    """Task 14: Generate a Study Pack (primer, 3 patterns, 5 Q&A, 1h exercise, 3 URL-checked resources, DOCX)."""
    clean_skill = skill.strip() or "Generative AI"
    content = _default_study_pack_payload(clean_skill)

    prompt = (
        f"Create an enterprise interview study pack for skill '{clean_skill}' targeted at a Senior GenAI/Data Lead "
        f"(Azure, GCP, Databricks, SQL, SAS, Power BI). Return JSON with keys: "
        f"primer (~250-300 words), patterns (list of 3 strings), qa (list of 5 dicts with question, answer), "
        f"mini_exercise (1-hour runnable task string)."
    )
    raw = _llm_json(llm, "Return concise JSON only. Do not fabricate URLs.", prompt)
    if raw:
        if isinstance(raw.get("primer"), str) and len(raw["primer"].split()) >= 40:
            content["primer"] = raw["primer"]
        if isinstance(raw.get("patterns"), list) and len(raw["patterns"]) >= 3:
            content["patterns"] = [str(x) for x in raw["patterns"][:3]]
        if isinstance(raw.get("qa"), list) and len(raw["qa"]) >= 3:
            normalized_qa = []
            for item in raw["qa"][:5]:
                if isinstance(item, dict) and item.get("question"):
                    normalized_qa.append(
                        {
                            "question": str(item["question"]),
                            "answer": str(item.get("answer", "")),
                        }
                    )
            if normalized_qa:
                content["qa"] = normalized_qa
        if isinstance(raw.get("mini_exercise"), str) and raw["mini_exercise"].strip():
            content["mini_exercise"] = raw["mini_exercise"]

    checker = url_checker or validate_url_status
    raw_resources = _curated_resources_for_skill(clean_skill)
    checked_resources: list[dict[str, Any]] = []
    for res in raw_resources:
        ok, code = checker(res["url"])
        checked_resources.append(
            {
                "title": res["title"],
                "url": res["url"],
                "http_status": code,
                "verified": bool(ok),
                "checked_at": utc_now_iso(),
            }
        )

    slug = sanitize_segment(clean_skill, max_length=40) or "Skill"
    out_dir = data_dir / "Learning" / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    docx_path = non_overwriting_path(out_dir / f"StudyPack_{slug}.docx")

    doc = DocxDocument()
    doc.add_heading(f"JobPilot Study Pack — {clean_skill}", level=1)
    doc.add_heading("Concept Primer", level=2)
    doc.add_paragraph(content["primer"])

    doc.add_heading("3 Architecture Patterns", level=2)
    for pat in content["patterns"]:
        doc.add_paragraph(pat, style="List Bullet")

    doc.add_heading("5 Interview Q&A", level=2)
    for idx, item in enumerate(content["qa"], start=1):
        p_q = doc.add_paragraph()
        p_q.add_run(f"Q{idx}: {item['question']}").bold = True
        doc.add_paragraph(f"Model Answer: {item['answer']}")

    doc.add_heading("Hands-On Mini-Exercise (1 Hour)", level=2)
    doc.add_paragraph(content["mini_exercise"])

    doc.add_heading("Cited Official Resources", level=2)
    for r in checked_resources:
        badge = "200 OK" if r["verified"] else f"UNVERIFIED (status={r['http_status']})"
        doc.add_paragraph(f"{r['title']} — {r['url']} [{badge}]", style="List Bullet")

    doc.save(str(docx_path))

    row = StudyPack(
        skill=clean_skill,
        job_id=job_id,
        docx_path=str(docx_path),
        content_json=content,
        resources_json=checked_resources,
        status="Started",
        ts=utc_now_iso(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def generate_flashcards_for_job(db: Session, job_id: int) -> list[Flashcard]:
    """Task 15: Auto-generate <=60-word SM-2 flashcards from JD skills, study packs, and weak mock turns."""
    job = db.get(Job, job_id)
    if job is None:
        return []

    existing_fronts = {row.front for row in db.execute(select(Flashcard)).scalars().all()}
    candidates: list[tuple[str, str, str]] = []

    skills_pool: list[str] = [str(s) for s in (job.keywords_json or [])]
    latest_score = db.execute(
        select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
    ).scalar_one_or_none()
    if latest_score:
        skills_pool.extend([str(s) for s in (latest_score.gaps_json or [])])
        skills_pool.extend([str(s) for s in (latest_score.matched_json or [])])

    seen_sk: set[str] = set()
    for skill in skills_pool:
        sk = str(skill).strip()
        if not sk or sk.lower() in seen_sk:
            continue
        seen_sk.add(sk.lower())
        if len(seen_sk) > 6:
            break
        front = _trim_words(f"[{job.title}] What key production trade-off matters most when implementing {sk}?")
        back = _trim_words(
            f"Balance latency, reliability, and cost for {sk}: enforce schema/quality validation, telemetry, "
            f"private cloud IAM/networking, and regression test suites before scale-out."
        )
        candidates.append((front, back, f"JD #{job.id}: {sk}"))

    packs = db.execute(select(StudyPack).where(StudyPack.job_id == job_id)).scalars().all()
    if not packs:
        packs = db.execute(select(StudyPack).order_by(StudyPack.id.desc()).limit(3)).scalars().all()
    for pack in packs:
        for qa in (pack.content_json or {}).get("qa", [])[:2]:
            q = _trim_words(str(qa.get("question", "")))
            a = _trim_words(str(qa.get("answer", "")))
            if q and a:
                candidates.append((q, a, f"StudyPack: {pack.skill}"))

    sessions = db.execute(
        select(InterviewSession).where(InterviewSession.job_id == job_id).order_by(InterviewSession.id.desc()).limit(3)
    ).scalars().all()
    for sess in sessions:
        for turn in sess.turns_json or []:
            if turn.get("speaker") == "candidate" and float(turn.get("combined_score", 10.0)) < 7.0:
                topic = str(turn.get("topic", "Architecture"))
                front = _trim_words(f"Refine your {topic} interview answer: what concrete metric and decision did you miss?")
                back = _trim_words(
                    f"State baseline vs outcome metric (% latency/cost/revenue), architectural constraint, "
                    f"and personal ownership decision clearly under 90 seconds."
                )
                candidates.append((front, back, f"MockSession #{sess.id}: {topic}"))

    created: list[Flashcard] = []
    now_iso = utc_now_iso()
    for front, back, source in candidates:
        if front in existing_fronts:
            continue
        card = Flashcard(
            front=front,
            back=back,
            source=source,
            job_id=job_id,
            ease=2.5,
            interval=1,
            next_review=now_iso,
            reps=0,
            ts=now_iso,
        )
        db.add(card)
        existing_fronts.add(front)
        created.append(card)

    db.commit()
    for c in created:
        db.refresh(c)
    return created


def get_due_flashcards(db: Session, limit: int = 15) -> list[Flashcard]:
    """Return daily review queue (up to 15 due flashcards ordered by next_review)."""
    now_iso = utc_now_iso()
    rows = db.execute(
        select(Flashcard)
        .where(Flashcard.next_review <= now_iso)
        .order_by(Flashcard.next_review.asc(), Flashcard.id.asc())
        .limit(min(15, max(1, limit)))
    ).scalars().all()
    return list(rows)


def review_flashcard_sm2(db: Session, card_id: int, rating: str) -> Flashcard | None:
    """Apply SM-2 spaced-repetition update for rating in {again, hard, good, easy}."""
    card = db.get(Flashcard, card_id)
    if card is None:
        return None

    quality_map = {
        "again": 1,
        "hard": 3,
        "good": 4,
        "easy": 5,
    }
    q = quality_map.get(rating.strip().lower())
    if q is None:
        raise ValueError(f"Invalid SM-2 rating '{rating}'. Expected again|hard|good|easy.")

    if q < 3:
        card.reps = 0
        card.interval = 1
    else:
        if card.reps == 0:
            card.interval = 1
        elif card.reps == 1:
            card.interval = 6
        else:
            card.interval = max(1, round(card.interval * card.ease))
        card.reps += 1

    new_ease = card.ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    card.ease = round(max(1.3, new_ease), 2)
    next_dt = datetime.now(timezone.utc) + timedelta(days=card.interval)
    card.next_review = next_dt.isoformat()
    db.commit()
    db.refresh(card)
    return card


def generate_company_playbook(
    db: Session,
    company_name: str,
    data_dir: Path,
    job_id: int | None = None,
    llm: LLMClient | None = None,
    url_checker: UrlChecker | None = None,
) -> CompanyPlaybook:
    """Task 16: Generate a source-cited company interview playbook with explicit unverified flags & gap overlay."""
    clean_company = company_name.strip()
    today_str = to_ist(utc_now()).date().isoformat()
    comp = db.execute(select(Company).where(Company.name == clean_company).limit(1)).scalar_one_or_none()
    job = db.get(Job, job_id) if job_id else None
    if job is None and comp is not None:
        job = db.execute(
            select(Job).where(Job.company_id == comp.id).order_by(Job.id.desc()).limit(1)
        ).scalar_one_or_none()

    brief = (
        db.execute(select(CompanyBrief).where(CompanyBrief.company_name == clean_company).limit(1)).scalar_one_or_none()
    )
    if brief is None and job is not None:
        brief = db.get(CompanyBrief, job.id)

    gaps: list[str] = []
    if job is not None:
        js = db.execute(
            select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
        ).scalar_one_or_none()
        if js and js.gaps_json:
            gaps = [str(g) for g in js.gaps_json]

    stack_signals = list((brief.brief_json or {}).get("ai_stack_signals", [])) if brief else []
    if not stack_signals and job is not None:
        stack_signals = [str(s) for s in (job.keywords_json or [])[:5]]
    if not stack_signals:
        stack_signals = ["Generative AI", "Cloud Architecture", "Data Pipelines"]

    sources: list[dict[str, Any]] = []
    checker = url_checker or validate_url_status
    candidate_urls: list[tuple[str, str]] = []
    if comp and comp.website:
        candidate_urls.append((f"{clean_company} Official Site", comp.website))
    if job and job.url:
        candidate_urls.append((f"{clean_company} Job Posting", job.url))
    if brief:
        for news in (brief.brief_json or {}).get("recent_news", []):
            if isinstance(news, dict) and news.get("url"):
                candidate_urls.append((str(news.get("headline", "Public Signal")), str(news["url"])))

    for label, u in candidate_urls[:5]:
        ok, code = checker(u)
        sources.append(
            {
                "claim_area": label,
                "url": u,
                "date": today_str,
                "http_status": code,
                "verified": bool(ok),
            }
        )

    interview_style = (
        str((brief.brief_json or {}).get("interview_style_signal", "")) if brief else ""
    ) or "System-design & architectural trade-off panel (⚠ unverified — inferred from role seniority)"

    rounds = [
        {"round": 1, "name": "Recruiter / Screening", "focus": "Experience summary, notice period, core stack alignment"},
        {"round": 2, "name": "Technical Deep-Dive", "focus": f"Hands-on architecture & failure modes in {', '.join(stack_signals[:3])}"},
        {"round": 3, "name": "System Design / Case Study", "focus": f"End-to-end scalable AI/Data platform design for {clean_company}"},
        {"round": 4, "name": "Leadership & Behavioral Panel", "focus": "Leading 2 concurrent projects, stakeholder management, trade-offs"},
    ]

    claims = [
        {
            "claim": f"Likely technical stack focus: {', '.join(stack_signals)}",
            "source_url": job.url if job else (comp.website if comp else ""),
            "date": today_str,
            "verified": bool(job and job.url),
            "flag": None if (job and job.url) else "⚠ unverified",
        },
        {
            "claim": f"Interview style signal: {interview_style}",
            "source_url": sources[0]["url"] if sources else "",
            "date": today_str,
            "verified": bool(brief and (brief.brief_json or {}).get("interview_style_signal") and sources),
            "flag": None if (brief and sources) else "⚠ unverified — no public Glassdoor/interview log URL verified",
        },
    ]

    personalized_probes = [
        {
            "gap_skill": g,
            "likely_probe": f"Expect probing on '{g}' because the JD lists it without strong explicit evidence in your ledger.",
            "recommended_action": f"Generate and review Study Pack for {g}.",
        }
        for g in (gaps or ["Domain-specific scale & compliance edge cases"])
    ]

    playbook_data: dict[str, Any] = {
        "company": clean_company,
        "rounds": rounds,
        "question_archetypes": ["Architecture Trade-offs", "Production Debugging", "AI Safety/Eval", "STAR Leadership"],
        "difficulty_signal": "Senior / Lead-Architect Bar",
        "known_focus_areas": stack_signals,
        "behavioral_style": interview_style,
        "claims": claims,
        "personalized_gap_probes": personalized_probes,
    }

    prompt = (
        f"Enrich an interview playbook for '{clean_company}' with role '{job.title if job else 'GenAI Lead'}' "
        f"using ONLY known signals {stack_signals} and gaps {gaps}. Return JSON keys: "
        f"question_archetypes (list[str]), difficulty_signal (str)."
    )
    extra = _llm_json(llm, "Never fabricate URLs or private company facts.", prompt)
    if extra:
        if isinstance(extra.get("question_archetypes"), list) and extra["question_archetypes"]:
            playbook_data["question_archetypes"] = [str(x) for x in extra["question_archetypes"][:6]]
        if isinstance(extra.get("difficulty_signal"), str) and extra["difficulty_signal"].strip():
            playbook_data["difficulty_signal"] = extra["difficulty_signal"]

    slug = sanitize_segment(clean_company, max_length=40) or "Company"
    pb_dir = data_dir / "Learning" / "Playbooks"
    pb_dir.mkdir(parents=True, exist_ok=True)
    docx_path = non_overwriting_path(pb_dir / f"Playbook_{slug}.docx")

    doc = DocxDocument()
    doc.add_heading(f"Interview Playbook — {clean_company}", level=1)
    doc.add_paragraph(f"Difficulty Signal: {playbook_data['difficulty_signal']}")
    doc.add_heading("Typical Interview Rounds", level=2)
    for r in rounds:
        doc.add_paragraph(f"Round {r['round']} — {r['name']}: {r['focus']}", style="List Bullet")

    doc.add_heading("Personalized Gap Probes", level=2)
    for gp in personalized_probes:
        doc.add_paragraph(f"{gp['gap_skill']}: {gp['likely_probe']} -> {gp['recommended_action']}", style="List Bullet")

    doc.add_heading("Source-Cited Claims & Verification Status", level=2)
    for cl in claims:
        flag = f" [{cl['flag']}]" if cl.get("flag") else " [VERIFIED]"
        doc.add_paragraph(f"{cl['claim']} | Source: {cl['source_url'] or 'None'} ({cl['date']}){flag}", style="List Bullet")
    doc.save(str(docx_path))

    existing = db.get(CompanyPlaybook, clean_company)
    if existing:
        existing.playbook_json = playbook_data
        existing.sources_json = sources
        existing.docx_path = str(docx_path)
        existing.ts = utc_now_iso()
        row = existing
    else:
        row = CompanyPlaybook(
            company=clean_company,
            playbook_json=playbook_data,
            sources_json=sources,
            docx_path=str(docx_path),
            ts=utc_now_iso(),
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_weakness_heatmap(db: Session, days: int = 30) -> list[dict[str, Any]]:
    """Task 17: Compute rolling 30-day per-topic score heatmap and green/yellow/red health status."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    rows = db.execute(
        select(TopicScore).where(TopicScore.ts >= cutoff).order_by(TopicScore.ts.desc())
    ).scalars().all()

    grouped: dict[str, list[float]] = {}
    for row in rows:
        grouped.setdefault(row.topic, []).append(float(row.score))

    heatmap: list[dict[str, Any]] = []
    for topic, scores in grouped.items():
        avg = round(sum(scores) / len(scores), 2)
        band = "green" if avg >= 8.0 else ("yellow" if avg >= 7.0 else "red")
        heatmap.append(
            {
                "topic": topic,
                "avg_score": avg,
                "attempts": len(scores),
                "band": band,
                "needs_practice": avg < 7.0,
                "recent_scores": scores[:5],
            }
        )
    heatmap.sort(key=lambda item: (item["avg_score"], -item["attempts"]))
    return heatmap


def generate_daily_briefing(
    db: Session,
    llm: LLMClient | None = None,
    force: bool = False,
) -> DailyBriefing:
    """Task 19: Generate concise <=5 bullet, <=150-word Daily AI Career Coach Briefing."""
    today_date = to_ist(utc_now()).date().isoformat()
    existing = db.execute(
        select(DailyBriefing).where(DailyBriefing.date == today_date).limit(1)
    ).scalar_one_or_none()
    if existing and not force:
        return existing

    yesterday_cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    recent_jobs = db.execute(select(Job).where(Job.created_at >= yesterday_cutoff)).scalars().all()
    top_jobs = db.execute(
        select(Job, JobScore)
        .join(JobScore, JobScore.job_id == Job.id)
        .order_by(JobScore.total.desc())
        .limit(2)
    ).all()
    heatmap = get_weakness_heatmap(db, days=30)
    weakest = heatmap[0] if heatmap else None
    due_cards = len(get_due_flashcards(db, limit=15))
    follow_ups = db.execute(
        select(Application).where(
            Application.follow_up_due.is_not(None),
            Application.status == ApplicationStatus.APPLIED,
        )
    ).scalars().all()
    latest_insight = db.execute(
        select(WeeklyInsight).order_by(WeeklyInsight.id.desc()).limit(1)
    ).scalar_one_or_none()

    if weakest and weakest["avg_score"] < 7.0:
        priority = f"Practice {weakest['topic']} mock questions (30d avg dropped to {weakest['avg_score']}/10)."
    elif top_jobs:
        j0, s0 = top_jobs[0]
        priority = f"Review and finalize application for {j0.title} (fit score {s0.total}/100)."
    else:
        priority = "Run daily job discovery or complete a 10-turn mock interview session."

    apply_str = (
        "; ".join(f"{j.title} ({s.total}/100)" for j, s in top_jobs)
        if top_jobs
        else f"{len(recent_jobs)} jobs discovered in last 24h; trigger discovery for fresh roles."
    )
    review_str = f"{due_cards} spaced-repetition flashcards due today (~10 min)."
    followup_str = f"{len(follow_ups)} applied roles eligible for follow-up nudge."
    insight_recs = (latest_insight.report_json or {}).get("recommendations", []) if latest_insight else []
    insight_str = (
        str(insight_recs[0])
        if insight_recs
        else "Keep STAR answers outcome-first with exact metrics and stack depth."
    )

    bullets = [
        {"label": "Today's priority", "text": _trim_words(priority, 24)},
        {"label": "Apply today", "text": _trim_words(apply_str, 24)},
        {"label": "Review", "text": _trim_words(review_str, 20)},
        {"label": "Follow-up", "text": _trim_words(followup_str, 20)},
        {"label": "Insight", "text": _trim_words(insight_str, 24)},
    ]

    brief_lines = [f"• {b['label']}: {b['text']}" for b in bullets]
    brief_text = "\n".join(brief_lines)
    # Enforce hard <=150 words cap
    words = brief_text.split()
    if len(words) > 150:
        brief_text = " ".join(words[:148]) + "..."

    brief_json = {
        "date": today_date,
        "bullets": bullets,
        "metrics": {
            "recent_jobs_24h": len(recent_jobs),
            "flashcards_due": due_cards,
            "follow_ups_pending": len(follow_ups),
            "weakest_topic": weakest["topic"] if weakest else None,
        },
    }

    if existing:
        existing.brief_json = brief_json
        existing.brief_text = brief_text
        existing.ts = utc_now_iso()
        row = existing
    else:
        row = DailyBriefing(
            date=today_date,
            brief_json=brief_json,
            brief_text=brief_text,
            ts=utc_now_iso(),
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return row


def generate_curriculum_roadmap(
    db: Session,
    data_dir: Path,
    llm: LLMClient | None = None,
    url_checker: UrlChecker | None = None,
) -> list[CurriculumWeek]:
    """Task 20: Build a dependency-sorted 12-week upskilling roadmap from real gaps & weak topics."""
    gap_counts: Counter[str] = Counter()
    for sg in db.execute(select(SkillGap)).scalars().all():
        gap_counts[sg.skill] += max(1, sg.frequency)
    for js in db.execute(select(JobScore)).scalars().all():
        for g in js.gaps_json or []:
            gap_counts[str(g)] += 1
    for hm in get_weakness_heatmap(db, days=30):
        if hm["avg_score"] < 7.0:
            gap_counts[hm["topic"]] += 3

    # Check salary-uplift benchmarks
    benchmarks = db.execute(select(SalaryBenchmark).where(SalaryBenchmark.p50.is_not(None))).scalars().all()
    demand_boost = 1.5 if benchmarks else 1.0
    prioritized_gaps = [
        skill for skill, _ in sorted(gap_counts.items(), key=lambda kv: kv[1] * demand_boost, reverse=True)
    ]

    existing_packs = {
        sp.skill.lower(): sp.id for sp in db.execute(select(StudyPack)).scalars().all()
    }

    # Replace active roadmap cleanly while keeping deterministic week 1..12 order
    db.execute(delete(CurriculumWeek))
    db.commit()

    created: list[CurriculumWeek] = []
    for week_no in range(1, 13):
        base_theme, base_project, cert = _CURRICULUM_BACKBONE[week_no - 1]
        gap_tag = prioritized_gaps[week_no - 1] if (week_no - 1) < len(prioritized_gaps) else None
        theme = f"{base_theme} ({gap_tag})" if gap_tag and gap_tag.lower() not in base_theme.lower() else base_theme

        pack_id = None
        if gap_tag:
            pack_id = existing_packs.get(gap_tag.lower())
            if pack_id is None and week_no <= 3:
                sp = generate_study_pack(
                    db=db,
                    skill=gap_tag,
                    data_dir=data_dir,
                    llm=llm,
                    url_checker=url_checker,
                )
                pack_id = sp.id
                existing_packs[gap_tag.lower()] = sp.id

        quiz = [
            {
                "question": f"What primary enterprise problem does {theme} solve at scale?",
                "options": [
                    "Latency, reliability, and governance trade-offs",
                    "Replacing SQL databases entirely",
                    "Eliminating monitoring needs",
                ],
                "answer_index": 0,
            },
            {
                "question": f"Which verification check gates production deployment for {theme}?",
                "options": [
                    "Ad-hoc manual spot checks only",
                    "Automated evaluation metrics + schema & latency regression checks",
                    "Skipping staging environments",
                ],
                "answer_index": 1,
            },
            {
                "question": f"How should you present {theme} in an executive architect interview?",
                "options": [
                    "List buzzwords without context",
                    "Cite architecture constraints, quantified impact, and fallback behavior",
                    "Avoid discussing trade-offs",
                ],
                "answer_index": 1,
            },
        ]

        row = CurriculumWeek(
            week_no=week_no,
            theme=theme,
            study_pack_id=pack_id,
            project=base_project,
            quiz_json=quiz,
            cert_suggestion=cert,
            status="Pending",
            ts=utc_now_iso(),
        )
        db.add(row)
        created.append(row)

    db.commit()
    for r in created:
        db.refresh(r)
    return created


def update_curriculum_week(db: Session, week_id: int, new_status: str) -> list[CurriculumWeek]:
    """Update week status (Done|Partial|Skipped|Pending) and auto-rebalance remaining weeks on Skipped."""
    allowed = {"Pending", "Done", "Partial", "Skipped"}
    if new_status not in allowed:
        raise ValueError(f"Invalid curriculum status '{new_status}'.")
    target = db.get(CurriculumWeek, week_id)
    if target is None:
        return []

    target.status = new_status
    if new_status == "Skipped":
        next_pending = db.execute(
            select(CurriculumWeek)
            .where(CurriculumWeek.week_no > target.week_no, CurriculumWeek.status == "Pending")
            .order_by(CurriculumWeek.week_no.asc())
            .limit(1)
        ).scalar_one_or_none()
        if next_pending and "[Rebalanced]" not in next_pending.project:
            next_pending.theme = f"{next_pending.theme} + Catch-up: {target.theme.split('(')[0].strip()}"[:250]
            next_pending.project = f"[Rebalanced from Week {target.week_no}] {next_pending.project}"
    db.commit()
    return list(db.execute(select(CurriculumWeek).order_by(CurriculumWeek.week_no.asc())).scalars().all())


def export_curriculum_docx(db: Session, data_dir: Path) -> Path:
    """Export 12-week Skills Curriculum Roadmap to DOCX for external mentor review."""
    out_dir = data_dir / "Learning"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = non_overwriting_path(out_dir / "Curriculum_Roadmap_12_Weeks.docx")

    weeks = db.execute(select(CurriculumWeek).order_by(CurriculumWeek.week_no.asc())).scalars().all()
    doc = DocxDocument()
    doc.add_heading("JobPilot — 12-Week Skills Curriculum Roadmap", level=1)
    for w in weeks:
        doc.add_heading(f"Week {w.week_no}: {w.theme} [{w.status}]", level=2)
        doc.add_paragraph(f"Mini-Project: {w.project}")
        doc.add_paragraph(f"Recommended Certification: {w.cert_suggestion}")
        if w.quiz_json:
            doc.add_paragraph("Weekly Checkpoint Quiz:")
            for q in w.quiz_json:
                doc.add_paragraph(str(q.get("question", "")), style="List Bullet")
    doc.save(str(target))
    return target
