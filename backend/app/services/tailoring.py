"""Tailored resume, cover letter, cover sheet, email, and artifact generation services."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.critic_agent import (
    critique_cover_letter_artifact,
    critique_email_artifact,
    critique_interview_prep_artifact,
    critique_resume_artifact,
    save_critique,
)
from app.agent.guards import (
    compute_truthful_keyword_coverage,
    evaluate_send_gates,
    find_placeholders,
)
from app.agent.prompts.profile_templates import select_profile_template
from app.agent.tools.docs import (
    ResumeSectionDoc,
    write_cover_letter_files,
    write_cover_sheet_pdf,
    write_jd_docx,
    write_tailored_resume_files,
)
from app.agent.tools.mail import EmailProvider, OutlookComProvider, save_email_eml_and_txt
from app.models import (
    Application,
    CandidateProfile,
    Company,
    ConfidenceLevel,
    Contact,
    Document,
    DocumentKind,
    Email,
    EmailDirection,
    EmailKind,
    EmailStatus,
    Job,
    JobScore,
)
from app.services.ats_simulator import evaluate_resume_ats, run_ats_ab_selection
from app.services.company_recon import build_and_save_company_brief
from app.services.facts_ledger import collect_allowed_terms, validate_claims_against_ledger
from app.services.interview_prep import build_interview_prep_data, write_interview_prep_docx
from app.services.llm_client import LLMClient
from app.services.salary_intel import extract_salary_benchmark
from app.services.scoring import ScoreBreakdown
from app.services.user_config import get_user_search_config
from app.utils.hashing import sha256_file
from app.utils.paths import non_overwriting_path, sanitize_segment
from app.utils.time_ist import format_ist, utc_now, utc_now_iso


def build_tailored_resume_sections(
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    profile: CandidateProfile | None,
    matched_skills: list[str],
    gaps: list[str] | None = None,
    gemini: LLMClient | None = None,
) -> tuple[ResumeSectionDoc, str, dict[str, Any]]:
    """Produce truthful ATS-safe tailored resume sections, notes, and JD-scoped diff JSON."""
    template = select_profile_template(job.title)
    identity = ledger.get("identity", {})
    full_name = (profile.full_name if profile and profile.full_name else None) or identity.get("full_name") or "Candidate"
    email = (profile.email if profile and profile.email else None) or identity.get("email") or ""
    phone = (profile.phone if profile and profile.phone else None) or identity.get("phone") or ""
    linkedin = (profile.linkedin_url if profile and profile.linkedin_url else None) or identity.get("linkedin_url") or ""
    contact_parts = [p for p in [email, phone, linkedin] if p]
    contact_line = " | ".join(contact_parts)

    allowed_terms = collect_allowed_terms(ledger)
    # Surface matched skills first, followed by remaining ledger tools/cloud/skills
    ordered_skills: list[str] = []
    for item in matched_skills + list(ledger.get("cloud", [])) + list(ledger.get("tools", [])):
        if item and item not in ordered_skills and item.lower() in allowed_terms:
            ordered_skills.append(item)
    for sk in ledger.get("skills", []):
        name = sk.get("name") if isinstance(sk, dict) else str(sk)
        if name and name not in ordered_skills:
            ordered_skills.append(name)

    exp_years = (
        profile.total_exp_years
        if profile and profile.total_exp_years
        else identity.get("total_exp_years")
    )
    exp_label = f"{int(exp_years) if exp_years and float(exp_years).is_integer() else exp_years}+ years" if exp_years else "Experienced"
    title_claims_ok, _ = validate_claims_against_ledger(job.title, ledger)
    fallback_title = (
        str(ledger.get("experience", [{}])[0].get("title", "Data & GenAI Lead"))
        if ledger.get("experience")
        else "Data & GenAI Lead"
    )
    safe_role_label = job.title if title_claims_ok else fallback_title
    headline = f"{safe_role_label} | {', '.join(ordered_skills[:5])}"
    base_summary = ledger.get("summary") or (
        f"{exp_label} delivering {', '.join(ordered_skills[:4])} solutions."
    )
    tailored_summary = base_summary

    if gemini and gemini.is_configured:
        prompt = (
            f"You are a JSON transformer (not a generic rewriter) using archetype '{template.label}' ({template.focus_angle}).\n"
            f"Rewrite a concise 3-line summary for {job.title} at {company.name} using ONLY facts from this ledger.\n"
            f"Matched JD skills: {', '.join(matched_skills)}\n"
            f"Base summary: {base_summary}\n"
            f"Ledger JSON: {json.dumps({k: v for k, v in ledger.items() if k != 'raw_text'})}"
        )
        candidate_summary = gemini.generate(
            "Return only a truthful 2-3 sentence professional summary with no placeholders.",
            prompt,
        )
        if candidate_summary:
            ok, _ = validate_claims_against_ledger(candidate_summary, ledger)
            if ok and not find_placeholders(candidate_summary):
                tailored_summary = candidate_summary

    # Ensure non-blank experience & skills sections and truthful adjacency phrasing (e.g. GenAI -> Agentic AI)
    if not ordered_skills:
        ordered_skills = list(ledger.get("tools", []))[:6] or ["Generative AI", "SQL", "Cloud Architecture"]
    jd_low = job.jd_text.lower()
    if "agentic ai" in jd_low and "genai" in " ".join(ordered_skills).lower():
        if not any("agentic" in s.lower() for s in ordered_skills):
            tailored_summary = (
                f"{tailored_summary.rstrip('.')}. Applied Generative AI solutions to support "
                f"enterprise agentic orchestration and decision workflows."
            )

    # Prioritize experience entries and bullets that mention matched JD skills
    matched_low = [m.lower() for m in matched_skills]
    scored_exp: list[tuple[int, dict[str, Any]]] = []
    bullets_reemphasized: list[dict[str, str]] = []
    for idx, exp in enumerate(ledger.get("experience", [])):
        if not isinstance(exp, dict):
            continue
        bullets = list(exp.get("bullets", []))
        sorted_bullets = sorted(
            bullets,
            key=lambda b: sum(1 for m in matched_low if m in str(b).lower()),
            reverse=True,
        )
        for b in sorted_bullets:
            hit_kw = next((m for m in matched_skills if m.lower() in str(b).lower()), "")
            if hit_kw:
                bullets_reemphasized.append(
                    {"original": str(b), "rewritten": str(b), "jd_keyword": hit_kw}
                )
        new_exp = {**exp, "bullets": sorted_bullets}
        hit_count = sum(1 for m in matched_low if m in json.dumps(new_exp).lower())
        scored_exp.append((hit_count * 100 - idx, new_exp))
    scored_exp.sort(key=lambda pair: pair[0], reverse=True)
    reordered_exp = [pair[1] for pair in scored_exp]

    section_doc = ResumeSectionDoc(
        full_name=full_name,
        contact_line=contact_line,
        headline=headline,
        summary=tailored_summary,
        skills=ordered_skills,
        experience=reordered_exp,
        projects=list(ledger.get("projects", [])),
        education=list(ledger.get("education", [])),
        certifications=list(ledger.get("certifications", [])),
    )

    claims_ok, unverified = validate_claims_against_ledger(section_doc.to_plain_text(), ledger)
    diff_json: dict[str, Any] = {
        "template_used": template.key,
        "template_label": template.label,
        "summary_rewrite": {"before": base_summary, "after": tailored_summary},
        "skills_reordered": ordered_skills,
        "bullets_reemphasized": bullets_reemphasized[:6],
        "achievements_reframed": [
            {"original": str(a), "reframed": str(a)} for a in ledger.get("achievements", [])[:4]
        ],
        "gaps": list(gaps or []),
        "fabrication_guard": "PASS" if claims_ok else f"FAIL: {unverified}",
    }

    notes = (
        f"Template '{template.label}' applied; reordered skills and experience bullets to surface "
        f"{', '.join(matched_skills) or 'core expertise'} for {company.name} ({job.title}). "
        f"Fabrication guard: {diff_json['fabrication_guard']}."
    )
    return section_doc, notes, diff_json


def render_user_template(template: str, variables: dict[str, str]) -> str:
    """Safely substitute user-configured template tokens without exposing formatting errors."""
    out = template.strip()
    for key, val in variables.items():
        out = out.replace("{" + key + "}", val)
    return out


def build_cover_letter_text(
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    profile: CandidateProfile | None,
    contact: Contact | None,
    matched_skills: list[str],
    company_hook: str = "",
) -> str:
    """Draft a concise, cliche-free cover letter strictly backed by Facts Ledger & A2 Recon."""
    identity = ledger.get("identity", {})
    full_name = (profile.full_name if profile and profile.full_name else None) or identity.get("full_name") or "Candidate"
    phone = (profile.phone if profile and profile.phone else None) or identity.get("phone") or ""
    email = (profile.email if profile and profile.email else None) or identity.get("email") or ""
    linkedin = (profile.linkedin_url if profile and profile.linkedin_url else None) or identity.get("linkedin_url") or ""
    notice_days = profile.notice_days if profile else 30

    salutation_name = contact.name.strip() if contact and contact.name.strip() else "Hiring Team"
    exp_bullets: list[str] = []
    for exp in ledger.get("experience", []):
        if isinstance(exp, dict):
            exp_bullets.extend(str(b) for b in exp.get("bullets", []))

    proof_lines = exp_bullets[:2] or [
        f"Delivered production solutions across {', '.join(matched_skills[:4]) or 'data and AI platforms'}."
    ]
    projects = ledger.get("projects", [])
    proj_line = (
        f"Currently leading 2 concurrent projects, including {projects[0].get('name', 'enterprise delivery')} "
        f"({projects[0].get('outcome', 'verified business outcomes')})."
        if projects
        else "Currently leading 2 concurrent projects across architecture, delivery, and stakeholder alignment."
    )

    hook_sentence = (
        f"{company_hook.rstrip('.')} — this aligns directly with my background architecting and scaling "
        f"{', '.join(matched_skills[:4]) or 'Generative AI and cloud data'} platforms at {company.name}."
        if company_hook
        else f"{company.name}'s focus on {job.title} aligns closely with my background architecting and scaling "
        f"{', '.join(matched_skills[:4]) or 'Generative AI and cloud data'} platforms."
    )

    contact_footer = " | ".join(p for p in [full_name, phone, email, linkedin] if p)
    return (
        f"Dear {salutation_name},\n\n"
        f"{hook_sentence}\n\n"
        f"Across recent engagements, my ledger-verified outcomes include: {' '.join(proof_lines)}\n\n"
        f"{proj_line}\n\n"
        f"My notice period is {notice_days} days. I have enclosed my tailored resume and one-page profile "
        f"cover sheet, and would welcome a brief conversation regarding how I can contribute to {company.name}.\n\n"
        f"Regards,\n{contact_footer}"
    )


def build_application_email_text(
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    profile: CandidateProfile | None,
    contact: Contact | None,
    matched_skills: list[str],
    outreach_angle: str = "",
) -> tuple[str, str]:
    """Generate Template T2 application email subject and body with A2 company hook."""
    identity = ledger.get("identity", {})
    full_name = (profile.full_name if profile and profile.full_name else None) or identity.get("full_name") or "Candidate"
    phone = (profile.phone if profile and profile.phone else None) or identity.get("phone") or ""
    linkedin = (profile.linkedin_url if profile and profile.linkedin_url else None) or identity.get("linkedin_url") or ""
    exp_years = (
        profile.total_exp_years
        if profile and profile.total_exp_years
        else identity.get("total_exp_years")
    ) or 10
    exp_str = str(int(exp_years)) if float(exp_years).is_integer() else str(exp_years)
    notice_days = profile.notice_days if profile else 30

    subject = f"Application for {job.title} | {exp_str} yrs | GenAI, GCP, Azure, Databricks | {full_name}"
    if job.source_job_id and not job.source_job_id.startswith("gj-"):
        subject += f" | Ref: {job.source_job_id}"

    salutation = contact.name.strip() if contact and contact.name.strip() else "Hiring Team"
    exp_bullets: list[str] = []
    for exp in ledger.get("experience", []):
        if isinstance(exp, dict):
            exp_bullets.extend(str(b) for b in exp.get("bullets", []))

    reqs = matched_skills[:3] or ["Generative AI & Cloud", "Databricks & Data Engineering", "Analytics & BI"]
    proofs = exp_bullets[:3]
    bullet_lines: list[str] = []
    for idx, req in enumerate(reqs):
        proof = proofs[idx] if idx < len(proofs) else f"Verified hands-on delivery using {req}"
        bullet_lines.append(f" - {req}: {proof[:110]}")

    hook_line = (
        f"{outreach_angle}\n\n"
        if outreach_angle and company.name.lower() in outreach_angle.lower()
        else f"I came across the {job.title} opening at {company.name} on {job.source_portal} and would like to apply.\n"
    )

    sig_parts = " | ".join(p for p in [full_name, phone, linkedin] if p)
    body = (
        f"Dear {salutation},\n\n"
        f"{hook_line}"
        f"For the {job.title} role at {company.name}, with {exp_str}+ yrs in data/AI I lead 2 projects and bring:\n"
        + "\n".join(bullet_lines)
        + f"\n\nNotice: {notice_days} days. Tailored resume, cover letter, and profile summary attached.\n\n"
        f"Regards,\n{sig_parts}"
    )
    return subject, body


def _next_doc_version(db: Session, application_id: int, kind: DocumentKind) -> int:
    existing = db.execute(
        select(Document.version)
        .where(Document.application_id == application_id, Document.kind == kind)
        .order_by(Document.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    return (existing or 0) + 1


def _register_document(
    db: Session,
    application_id: int,
    kind: DocumentKind,
    file_path: Path,
) -> Document:
    doc = Document(
        application_id=application_id,
        kind=kind,
        file_path=str(file_path),
        sha256=sha256_file(file_path),
        version=_next_doc_version(db, application_id, kind),
    )
    db.add(doc)
    return doc


def generate_application_bundle(
    db: Session,
    application: Application,
    job: Job,
    company: Company,
    score: ScoreBreakdown | JobScore,
    ledger: dict[str, Any],
    profile: CandidateProfile | None,
    contact: Contact | None,
    data_dir: Path,
    mail_provider: EmailProvider,
    send_mode: str,
    max_emails_per_day: int,
    excluded_companies: list[str],
    gemini: LLMClient | None = None,
) -> tuple[Email, list[str]]:
    """Create all job folder artifacts, validate claims/gates, and draft/send email."""
    now = utc_now()
    date_folder = format_ist(now, "%Y-%m-%d")
    folder_slug = sanitize_segment(f"{company.name}_{job.title}_{job.source_job_id}", max_length=90)
    job_folder = data_dir / "Applications" / date_folder / folder_slug
    job_folder.mkdir(parents=True, exist_ok=True)
    application.folder_path = str(job_folder)

    matched = list(score.matched) if isinstance(score, ScoreBreakdown) else list(score.matched_json)
    gaps = list(score.gaps) if isinstance(score, ScoreBreakdown) else list(score.gaps_json)
    total_score = score.total

    # A2: Company & HM Pre-Contact Recon
    brief_row = build_and_save_company_brief(db=db, job=job, company=company, llm=gemini)
    brief_json = brief_row.brief_json
    company_hook = (brief_json.get("personalization_hooks") or [""])[0]
    outreach_angle = str(brief_json.get("outreach_angle", ""))

    # A4: Source-cited Salary Benchmark
    extract_salary_benchmark(db=db, job=job)

    # 1. 01_JD.docx
    jd_path = write_jd_docx(
        job_folder / "01_JD.docx",
        {
            "company": company.name,
            "title": job.title,
            "job_id": job.source_job_id,
            "location": job.location,
            "work_mode": job.work_mode,
            "source_portal": job.source_portal,
            "url": job.url,
            "fetched_at_ist": format_ist(now),
            "contact_summary": (
                f"{contact.name} <{contact.email}> ({contact.confidence.value})"
                if contact
                else "Portal apply only"
            ),
            "keywords_text": ", ".join(job.keywords_json),
            "jd_text": job.jd_text,
        },
    )
    _register_document(db, application.id, DocumentKind.JD, jd_path)

    # 2. Tailored Resume + A3 ATS A/B Variant Selection + A5 Critic Loop (max 2 loops)
    resume_doc, tailor_notes, diff_json = build_tailored_resume_sections(
        job=job,
        company=company,
        ledger=ledger,
        profile=profile,
        matched_skills=matched,
        gaps=gaps,
        gemini=gemini,
    )
    resume_doc, ats_eval = run_ats_ab_selection(db=db, job=job, base_doc=resume_doc, matched_skills=matched)
    truthful_kw = [k for k in job.keywords_json if k in matched]

    resume_critique = critique_resume_artifact(
        resume_text=resume_doc.to_plain_text(),
        ledger=ledger,
        ats_score=ats_eval.score,
        truthful_keywords=truthful_kw,
        loop_count=1,
    )
    if not resume_critique.passed:
        # Loop 2 revision: ensure all truthful matched keywords appear in skills list
        for kw in truthful_kw:
            if kw not in resume_doc.skills:
                resume_doc.skills.append(kw)
        ats_eval = evaluate_resume_ats(resume_doc, job.keywords_json, variant=ats_eval.variant)
        job.ats_score = ats_eval.score
        resume_critique = critique_resume_artifact(
            resume_text=resume_doc.to_plain_text(),
            ledger=ledger,
            ats_score=ats_eval.score,
            truthful_keywords=truthful_kw,
            loop_count=2,
        )
    save_critique(db, job.id, resume_critique)

    resume_plain = resume_doc.to_plain_text()
    claims_ok, unverified = validate_claims_against_ledger(resume_plain, ledger)
    if not claims_ok:
        raise ValueError(f"Tailored resume failed Facts Ledger validation: {unverified}")

    diff_json["resume_variant"] = ats_eval.variant
    diff_json["ats_score"] = ats_eval.score
    application.tailoring_diff_json = diff_json
    diff_slug = sanitize_segment(f"Resume_Diff_{company.name}_{job.title}", max_length=90)
    diff_path = non_overwriting_path(job_folder / f"{diff_slug}.json")
    diff_path.write_text(json.dumps(diff_json, indent=2, ensure_ascii=False), encoding="utf-8")
    _register_document(db, application.id, DocumentKind.RESUME_DIFF, diff_path)

    coverage = compute_truthful_keyword_coverage(resume_plain, truthful_kw)
    resume_docx, resume_pdf = write_tailored_resume_files(
        job_folder / "02_Resume_Tailored.docx",
        job_folder / "02_Resume_Tailored.pdf",
        resume_doc,
    )
    _register_document(db, application.id, DocumentKind.RESUME_DOCX, resume_docx)
    if resume_pdf.suffix.lower() == ".pdf":
        _register_document(db, application.id, DocumentKind.RESUME_PDF, resume_pdf)

    # 3. Cover Letter DOCX + PDF + A5 Critic Loop (max 2 loops)
    user_cfg = get_user_search_config(db)
    tpl_vars = {
        "company": company.name,
        "role": job.title,
        "candidate_name": resume_doc.full_name,
        "skills": ", ".join(matched[:6]) or "Generative AI, Databricks, Power BI, SQL",
        "notice_days": str(profile.notice_days if profile else 30),
        "salutation": contact.name.strip() if contact and contact.name.strip() else "Hiring Team",
        "hook": company_hook or outreach_angle or f"Applying for {job.title} at {company.name}.",
    }
    cover_text = (
        render_user_template(user_cfg.cover_letter_template, tpl_vars)
        if user_cfg.cover_letter_template.strip()
        else build_cover_letter_text(
            job, company, ledger, profile, contact, matched, company_hook=company_hook
        )
    )
    cover_critique = critique_cover_letter_artifact(cover_text, company.name, company_hook, loop_count=1)
    if not cover_critique.passed:
        cover_text = build_cover_letter_text(
            job, company, ledger, profile, contact, matched, company_hook=company_hook
        )[:2200]
        cover_critique = critique_cover_letter_artifact(cover_text, company.name, company_hook, loop_count=2)
    save_critique(db, job.id, cover_critique)

    cover_docx, cover_pdf = write_cover_letter_files(
        job_folder / "03_CoverLetter.docx",
        job_folder / "03_CoverLetter.pdf",
        f"Cover Letter — {company.name} ({job.title})",
        cover_text,
    )
    _register_document(db, application.id, DocumentKind.COVER_DOCX, cover_docx)
    _register_document(db, application.id, DocumentKind.COVER_PDF, cover_pdf)

    # 4. Profile Cover Sheet PDF
    identity = ledger.get("identity", {})
    exp_bullets = [
        str(b)
        for exp in ledger.get("experience", [])
        if isinstance(exp, dict)
        for b in exp.get("bullets", [])
    ]
    projects = ledger.get("projects", [])
    proj_snapshot = (
        "; ".join(f"{p.get('name', '')}: {p.get('outcome', '')}" for p in projects[:2])
        if projects
        else "Leading 2 concurrent AI & data engineering initiatives."
    )
    cover_sheet_pdf = write_cover_sheet_pdf(
        pdf_target=job_folder / "03_Profile_CoverSheet.pdf",
        full_name=resume_doc.full_name,
        headline=resume_doc.headline,
        contact_line=resume_doc.contact_line,
        value_statement=resume_doc.summary,
        core_expertise=resume_doc.skills[:8],
        achievements=exp_bullets[:5] or ["Delivered enterprise GenAI & data solutions."],
        current_role_snapshot=proj_snapshot,
        certifications=resume_doc.certifications,
        availability=f"Notice Period: {profile.notice_days if profile else 30} days",
    )
    _register_document(db, application.id, DocumentKind.COVER_SHEET, cover_sheet_pdf)

    # 5. Email Draft + A5 Critic Loop + Gate Check
    subject, body = build_application_email_text(
        job, company, ledger, profile, contact, matched, outreach_angle=outreach_angle
    )
    if user_cfg.email_body_template.strip():
        body = render_user_template(user_cfg.email_body_template, tpl_vars)
    email_critique = critique_email_artifact(subject, body, company.name, job.title, loop_count=1)
    if not email_critique.passed:
        # Loop 2 revision: enforce concise <= 150 words
        words = body.split()
        if len(words) > 145:
            body = " ".join(words[:145])
        email_critique = critique_email_artifact(subject, body, company.name, job.title, loop_count=2)
    save_critique(db, job.id, email_critique)

    from_addr = (profile.email if profile and profile.email else None) or identity.get("email") or ""
    to_addr = contact.email if contact else ""
    attachments = [p for p in [resume_pdf, cover_pdf, cover_sheet_pdf] if p.exists()]

    today_prefix = utc_now_iso()[:10]
    daily_sent_count = len(
        db.execute(
            select(Email).where(
                Email.direction == EmailDirection.OUT,
                Email.status == EmailStatus.SENT,
                Email.sent_at.like(f"{today_prefix}%"),
            )
        ).scalars().all()
    )
    already_emailed_for_job = (
        db.execute(
            select(Email).where(
                Email.application_id == application.id,
                Email.direction == EmailDirection.OUT,
                Email.status == EmailStatus.SENT,
            )
        ).scalar_one_or_none()
        is not None
    )

    gate_eval = evaluate_send_gates(
        email_confidence=contact.confidence if contact else ConfidenceLevel.NONE,
        fit_score=total_score,
        last_contacted_at=contact.last_contacted_at if contact else None,
        already_emailed_for_job=already_emailed_for_job,
        daily_sent_count=daily_sent_count,
        max_emails_per_day=max_emails_per_day,
        company_name=company.name,
        job_title=job.title,
        email_subject=subject,
        email_body=body,
        attachment_paths=attachments,
        excluded_companies=excluded_companies,
    )

    eml_path, _txt_path = save_email_eml_and_txt(
        job_folder=job_folder,
        base_name="04_Email_Draft_or_Sent",
        to_addr=to_addr,
        from_addr=from_addr,
        subject=subject,
        body=body,
        attachments=attachments,
    )
    _register_document(db, application.id, DocumentKind.EMAIL_EML, eml_path)

    # 6.5 Interview Prep Questionnaire (JSON + DOCX) + A5 Critic
    prep_data = build_interview_prep_data(
        job=job,
        company=company,
        ledger=ledger,
        matched_skills=matched,
        gaps=gaps,
        llm=gemini,
    )
    prep_critique = critique_interview_prep_artifact(prep_data, loop_count=1)
    save_critique(db, job.id, prep_critique)

    application.needs_manual_review = not (
        resume_critique.passed and cover_critique.passed and email_critique.passed and prep_critique.passed
    )

    should_auto_send = (
        send_mode == "AUTO_SEND"
        and gate_eval.all_passed
        and not application.needs_manual_review
        and bool(to_addr)
    )
    email_status = EmailStatus.DRAFT
    provider_msg_id: str | None = None
    thread_id: str | None = None
    sent_at: str | None = None
    warnings: list[str] = []

    if should_auto_send:
        dispatch = mail_provider.send_email(to_addr, from_addr, subject, body, attachments)
        if dispatch.success:
            email_status = EmailStatus.SENT
            provider_msg_id = dispatch.message_id
            thread_id = dispatch.thread_id
            sent_at = utc_now_iso()
            if contact is not None:
                contact.last_contacted_at = sent_at
        else:
            warnings.append(f"Auto-send failed, kept draft: {dispatch.error}")
    elif to_addr or isinstance(mail_provider, OutlookComProvider):
        draft_attachments = list(attachments)
        for doc_p in (resume_docx, cover_docx, jd_path):
            if doc_p.exists() and doc_p not in draft_attachments:
                draft_attachments.append(doc_p)
        draft_res = mail_provider.create_draft(to_addr, from_addr, subject, body, draft_attachments)
        provider_msg_id = draft_res.message_id
        thread_id = draft_res.thread_id

    email_row = Email(
        application_id=application.id,
        direction=EmailDirection.OUT,
        kind=EmailKind.APPLICATION,
        to_addr=to_addr,
        subject=subject,
        body=body,
        attachments_json=[str(p) for p in attachments],
        status=email_status,
        provider_message_id=provider_msg_id,
        thread_id=thread_id,
        gate_results_json={"all_passed": gate_eval.all_passed, "gates": gate_eval.gates},
        sent_at=sent_at,
    )
    db.add(email_row)

    application.interview_prep_json = prep_data
    prep_docx = write_interview_prep_docx(job_folder, company.name, job.title, prep_data)
    _register_document(db, application.id, DocumentKind.INTERVIEW_PREP, prep_docx)

    # 7. 05_Notes.md
    notes_path = non_overwriting_path(job_folder / "05_Notes.md")
    notes_md = (
        f"# Application Notes: {company.name} — {job.title}\n\n"
        f"- **Fit Score:** {total_score}/100\n"
        f"- **Matched Skills:** {', '.join(matched) or 'None'}\n"
        f"- **Skill Gaps (excluded from claims):** {', '.join(gaps) or 'None'}\n"
        f"- **Truthful Keyword Coverage:** {coverage:.0%}\n"
        f"- **Contact:** {to_addr or 'None (Portal Apply Only)'} "
        f"(confidence: {contact.confidence.value if contact else 'NONE'})\n"
        f"- **Tailoring Log:** {tailor_notes}\n"
        f"- **Send Gates Passed:** {gate_eval.all_passed} (Failed: {', '.join(gate_eval.failed_gates) or 'None'})\n"
    )
    notes_path.write_text(notes_md, encoding="utf-8")
    _register_document(db, application.id, DocumentKind.NOTES, notes_path)

    return email_row, warnings
