"""Tasks 13 & 18: STAR Story Bank Builder, Cosine Story Matcher, and Phrasing A/B Bandit."""

from __future__ import annotations

import hashlib
import math
import random
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import StoryBank, StoryVariant
from app.utils.paths import non_overwriting_path
from app.utils.time_ist import utc_now_iso

_METRIC_RE = re.compile(r"\b\d+(?:\.\d+)?(?:%|x|\+)?\b", re.IGNORECASE)
_EMBED_DIM = 64


def compute_text_embedding(text: str) -> list[float]:
    """Compute a deterministic normalized 64-dim hashed feature vector for cosine matching."""
    vec = [0.0] * _EMBED_DIM
    tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
    if not tokens:
        return vec
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % _EMBED_DIM
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 5) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return round(sum(x * y for x, y in zip(a, b, strict=True)), 4)


def compute_story_strength(star: dict[str, str]) -> float:
    """Score STAR story 0-100: metric present, scope clarity, ownership, <=90s (~210 words)."""
    combined = " ".join(star.get(k, "") for k in ("situation", "task", "action", "result"))
    words = len(combined.split())
    score = 40.0
    if _METRIC_RE.search(star.get("result", "") + " " + combined):
        score += 25.0
    if any(w in combined.lower() for w in ("led", "architected", "designed", "built", "delivered", "migrated")):
        score += 15.0
    if star.get("task", "").strip() and not star["task"].startswith("["):
        score += 10.0
    if 25 <= words <= 210:
        score += 10.0
    elif words > 210:
        score -= 5.0
    return round(min(100.0, max(0.0, score)), 1)


def _generate_three_variants(star: dict[str, str]) -> list[tuple[str, str]]:
    """Generate A (outcome-first), B (problem-first), and C (scope-first) phrasings."""
    s = star.get("situation", "")
    t = star.get("task", "")
    a = star.get("action", "")
    r = star.get("result", "")
    return [
        ("A_outcome_first", f"{r} — achieved by {a.rstrip('.')} in {s}.".strip()),
        ("B_problem_first", f"Faced with {s}, my task was {t}. I {a.rstrip('.')} resulting in {r}.".strip()),
        ("C_scope_first", f"Leading this initiative ({t}), I executed {a.rstrip('.')} and delivered {r}.".strip()),
    ]


def extract_stories_from_ledger(db: Session, ledger: dict[str, Any]) -> list[StoryBank]:
    """Extract STAR stories + 3 A/B/C variants from Facts Ledger bullets and projects."""
    existing_bullets = {row.source_bullet for row in db.execute(select(StoryBank)).scalars().all()}
    candidates: list[tuple[str, str, list[str]]] = []

    for exp in ledger.get("experience", []):
        if not isinstance(exp, dict):
            continue
        employer = exp.get("employer") or "Enterprise Engagement"
        title = exp.get("title") or "Lead"
        for bullet in exp.get("bullets", []):
            b_str = str(bullet).strip()
            if b_str:
                candidates.append((f"{title} @ {employer}", b_str, ["Experience", str(employer)]))

    for proj in ledger.get("projects", []):
        if not isinstance(proj, dict):
            continue
        name = str(proj.get("name", "Key Project"))
        outcome = str(proj.get("outcome", "")).strip()
        tech = [str(t) for t in proj.get("tech", [])]
        if outcome:
            candidates.append((name, f"{name}: {outcome}", ["Project", *tech[:4]]))

    for ach in ledger.get("achievements", []):
        a_str = str(ach).strip()
        if a_str:
            candidates.append(("Achievement", a_str, ["Achievement"]))

    created: list[StoryBank] = []
    for title, raw_bullet, tags in candidates:
        if raw_bullet in existing_bullets:
            continue
        metrics = _METRIC_RE.findall(raw_bullet)
        result_text = (
            f"Delivered measurable impact ({', '.join(metrics[:2])}) — {raw_bullet}"
            if metrics
            else raw_bullet
        )
        star = {
            "situation": f"In role '{title}'",
            "task": "Own architecture, delivery, and measurable production outcomes",
            "action": raw_bullet,
            "result": result_text,
        }
        emb = compute_text_embedding(f"{title} {raw_bullet} {' '.join(tags)}")
        strength = compute_story_strength(star)
        story = StoryBank(
            title=title[:250],
            star_json=star,
            embedding_json=emb,
            strength_score=strength,
            tags_json=tags,
            source_bullet=raw_bullet,
            is_approved=False,
            ts=utc_now_iso(),
        )
        db.add(story)
        db.flush()

        for label, text in _generate_three_variants(star):
            db.add(
                StoryVariant(
                    story_id=story.id,
                    variant_label=label,
                    text=text,
                    uses=0,
                    avg_score=0.0,
                    ts=utc_now_iso(),
                )
            )
        created.append(story)

    db.commit()
    return created


def match_stories_for_question(
    db: Session,
    question: str,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Retrieve top-K STAR stories by cosine similarity to the interview question."""
    q_vec = compute_text_embedding(question)
    stories = db.execute(select(StoryBank)).scalars().all()
    scored: list[tuple[float, StoryBank]] = []
    for st in stories:
        sim = cosine_similarity(q_vec, st.embedding_json)
        scored.append((sim, st))
    scored.sort(key=lambda pair: (pair[0], pair[1].strength_score), reverse=True)

    return [
        {
            "story_id": st.id,
            "title": st.title,
            "similarity": sim,
            "strength_score": st.strength_score,
            "star": st.star_json,
            "tags": st.tags_json,
        }
        for sim, st in scored[:top_k]
    ]


def select_story_variant_bandit(
    db: Session,
    story_id: int,
    epsilon: float = 0.2,
) -> StoryVariant | None:
    """Epsilon-greedy bandit selection across A/B/C story phrasing variants."""
    variants = db.execute(
        select(StoryVariant).where(StoryVariant.story_id == story_id)
    ).scalars().all()
    if not variants:
        return None
    unexplored = [v for v in variants if v.uses < 5]
    if unexplored or random.random() < epsilon:
        return random.choice(unexplored or variants)
    return max(variants, key=lambda v: v.avg_score)


def record_variant_score(db: Session, variant_id: int, score: float) -> StoryVariant | None:
    """Update running average score and usage count for an A/B/C phrasing variant."""
    variant = db.get(StoryVariant, variant_id)
    if variant is None:
        return None
    new_uses = variant.uses + 1
    variant.avg_score = round(((variant.avg_score * variant.uses) + score) / new_uses, 2)
    variant.uses = new_uses
    db.commit()
    return variant


def export_story_bank_docx(db: Session, data_dir: Path) -> Path:
    """Export all STAR stories and variant win rates to DATA_DIR/Learning/Story_Bank.docx."""
    out_dir = data_dir / "Learning"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = non_overwriting_path(out_dir / "Story_Bank.docx")

    doc = DocxDocument()
    doc.add_heading("JobPilot — Personal STAR Story Bank", level=1)
    stories = db.execute(select(StoryBank).order_by(StoryBank.strength_score.desc())).scalars().all()
    for idx, st in enumerate(stories, start=1):
        doc.add_heading(f"{idx}. {st.title} (Strength: {st.strength_score}/100)", level=2)
        for k in ("situation", "task", "action", "result"):
            p = doc.add_paragraph()
            p.add_run(f"{k.upper()}: ").bold = True
            p.add_run(str(st.star_json.get(k, "")))
        variants = db.execute(
            select(StoryVariant).where(StoryVariant.story_id == st.id)
        ).scalars().all()
        if variants:
            doc.add_paragraph("Phrasing Variants (A/B/C):")
            for v in variants:
                doc.add_paragraph(
                    f"[{v.variant_label} | uses={v.uses}, avg={v.avg_score}] {v.text}",
                    style="List Bullet",
                )
    doc.save(str(target))
    return target
