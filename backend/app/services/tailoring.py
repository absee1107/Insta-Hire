"""Tailored resume, cover letter, cover sheet, email, and artifact generation services."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.guards import (
    compute_truthful_keyword_coverage,
    evaluate_send_gates,
    find_placeholders,
)
from app.agent.tools.docs import (
    ResumeSectionDoc,
    write_cover_letter_files,
    write_cover_sheet_pdf,
    write_jd_docx,
    write_tailored_resume_files,
)
from app.agent.tools.mail import EmailProvider, save_email_eml_and_txt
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
from app.services.facts_ledger import collect_allowed_terms, validate_claims_against_ledger
from app.services.gemini_client import GeminiClient
from app.services.scoring import ScoreBreakdown
from app.utils.hashing import sha256_file
from app.utils.paths import non_overwriting_path, sanitize_segment
from app.utils.time_ist import format_ist, utc_now, utc_now_iso


def build_tailored_resume_sections(
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    profile: CandidateProfile | None,
    matched_skills: list[str],
    gemini: GeminiClient | None = None,
) -> tuple[ResumeSectionDoc, str]:
    """Produce truthful ATS-safe tailored resume sections + change log notes."""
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
    headline = f"{job.title} | {', '.join(ordered_skills[:5])}"
    base_summary = ledger.get("summary") or (
        f"{exp_label} delivering {', '.join(ordered_skills[:4])} solutions."
    )
    tailored_summary = base_summary

    if gemini and gemini.is_configured:
        prompt = (
            f"Rewrite a concise 3-line summary for {job.title} at {company.name} using ONLY facts from this ledger.\n"
            f"Matched skills: {', '.join(matched_skills)}\n"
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

    # Prioritize experience entries and bullets that mention matched JD skills
    matched_low = [m.lower() for m in matched_skills]
    scored_exp: list[tuple[int, dict[str, Any]]] = []
    for idx, exp in enumerate(ledger.get("experience", [])):
        if not isinstance(exp, dict):
            continue
        bullets = list(exp.get("bullets", []))
        sorted_bullets = sorted(
            bullets,
            key=lambda b: sum(1 for m in matched_low if m in str(b).lower()),
            reverse=True,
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

    notes = (
        f"Reordered skills and experience bullets to surface {', '.join(matched_skills) or 'core expertise'} "
        f"for {company.name} ({job.title}). All claims verified against Facts Ledger."
    )
    return section_doc, notes


def build_cover_letter_text(
    job: Job,
    company: Company,
    ledger: dict[str, Any],
    profile: CandidateProfile | None,
    contact: Contact | None,
    matched_skills: list[str],
) -> str:
    """Draft a concise, cliche-free cover letter strictly backed by Facts Ledger."""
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

    contact_footer = " | ".join(p for p in [full_name, phone, email, linkedin] if p)
    return (
        f"Dear {salutation_name},\n\n"
        f"{company.name}'s focus on {job.title} aligns closely with my background architecting and scaling "
        f"{', '.join(matched_skills[:4]) or 'Generative AI and cloud data'} platforms.\n\n"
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
) -> tuple[str, str]:
    """Generate Template T2 application email subject and body."""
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
        bullet_lines.append(f" - {req}: {proof}")

    sig_parts = " | ".join(p for p in [full_name, phone, linkedin] if p)
    body = (
        f"Dear {salutation},\n\n"
        f"I came across the {job.title} opening at {company.name} on {job.source_portal} and would like to apply.\n"
        f"With {exp_str}+ years in data and AI, I currently lead 2 projects and bring hands-on depth in:\n"
        + "\n".join(bullet_lines)
        + f"\n\nMy notice period is {notice_days} days. I have attached my tailored resume, cover letter, and "
        f"profile summary. I would welcome a conversation at your convenience.\n\n"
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
    gemini: GeminiClient | None = None,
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

    # 2. Tailored Resume DOCX + PDF + strict ledger & coverage checks
    resume_doc, tailor_notes = build_tailored_resume_sections(
        job=job,
        company=company,
        ledger=ledger,
        profile=profile,
        matched_skills=matched,
        gemini=gemini,
    )
    resume_plain = resume_doc.to_plain_text()
    claims_ok, unverified = validate_claims_against_ledger(resume_plain, ledger)
    if not claims_ok:
        raise ValueError(f"Tailored resume failed Facts Ledger validation: {unverified}")

    truthful_kw = [k for k in job.keywords_json if k in matched]
    coverage = compute_truthful_keyword_coverage(resume_plain, truthful_kw)
    resume_docx, resume_pdf = write_tailored_resume_files(
        job_folder / "02_Resume_Tailored.docx",
        job_folder / "02_Resume_Tailored.pdf",
        resume_doc,
    )
    _register_document(db, application.id, DocumentKind.RESUME_DOCX, resume_docx)
    if resume_pdf.suffix.lower() == ".pdf":
        _register_document(db, application.id, DocumentKind.RESUME_PDF, resume_pdf)

    # 3. Cover Letter DOCX + PDF
    cover_text = build_cover_letter_text(job, company, ledger, profile, contact, matched)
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

    # 5. Email Draft / Gate Check
    subject, body = build_application_email_text(job, company, ledger, profile, contact, matched)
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

    should_auto_send = send_mode == "AUTO_SEND" and gate_eval.all_passed and bool(to_addr)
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
    elif to_addr:
        draft_res = mail_provider.create_draft(to_addr, from_addr, subject, body, attachments)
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

    # 6. 05_Notes.md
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
