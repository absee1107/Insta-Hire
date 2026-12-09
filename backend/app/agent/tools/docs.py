"""DOCX and ATS-safe ReportLab PDF document generation with Markdown fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.utils.paths import non_overwriting_path

logger = logging.getLogger(__name__)


@dataclass
class ResumeSectionDoc:
    """Structured ATS-safe tailored resume content."""

    full_name: str
    contact_line: str
    headline: str
    summary: str
    skills: list[str]
    experience: list[dict[str, Any]]
    projects: list[dict[str, Any]]
    education: list[str]
    certifications: list[str]

    def to_plain_text(self) -> str:
        """Render full text for ledger validation, keyword coverage, and diffing."""
        lines: list[str] = [
            self.full_name,
            self.contact_line,
            self.headline,
            "",
            "Summary",
            self.summary,
            "",
            "Skills",
            ", ".join(self.skills),
            "",
            "Experience",
        ]
        for exp in self.experience:
            header = " | ".join(
                str(p)
                for p in [exp.get("title"), exp.get("employer"), exp.get("location")]
                if p
            )
            dates = " - ".join(str(d) for d in [exp.get("start"), exp.get("end")] if d)
            if dates:
                header = f"{header} ({dates})" if header else dates
            if header:
                lines.append(header)
            for bullet in exp.get("bullets", []):
                lines.append(f"- {bullet}")
        if self.projects:
            lines.extend(["", "Projects"])
            for proj in self.projects:
                lines.append(f"- {proj.get('name', '')}: {proj.get('outcome', '')}")
        if self.education:
            lines.extend(["", "Education", *[f"- {e}" for e in self.education]])
        if self.certifications:
            lines.extend(["", "Certifications", *[f"- {c}" for c in self.certifications]])
        return "\n".join(lines).strip()


def _escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _write_pdf_lines(target: Path, title: str, blocks: list[tuple[str, str]]) -> Path:
    """Render an ATS-safe single-column PDF using ReportLab (no tables or images)."""
    final_path = non_overwriting_path(target)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "JPTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=19,
        spaceAfter=4,
    )
    heading_style = ParagraphStyle(
        "JPHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        spaceBefore=8,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "JPBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        spaceAfter=3,
    )

    doc = SimpleDocTemplate(
        str(final_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=title,
    )
    story: list[Any] = [Paragraph(_escape_xml(title), title_style), Spacer(1, 2 * mm)]
    for kind, text in blocks:
        if not text.strip():
            continue
        style = heading_style if kind == "h" else body_style
        story.append(Paragraph(_escape_xml(text), style))
    doc.build(story)
    return final_path


def write_jd_docx(target: Path, jd_payload: dict[str, Any]) -> Path:
    """Write 01_JD.docx containing full JD metadata, keywords, and contact info."""
    final_path = non_overwriting_path(target)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()
    doc.add_heading(f"{jd_payload.get('company', '')} — {jd_payload.get('title', '')}", level=1)
    for label, key in [
        ("Job ID", "job_id"),
        ("Location", "location"),
        ("Work Mode", "work_mode"),
        ("Source Portal", "source_portal"),
        ("URL", "url"),
        ("Date Fetched (IST)", "fetched_at_ist"),
        ("Contact Found", "contact_summary"),
        ("Extracted Keywords", "keywords_text"),
    ]:
        p = doc.add_paragraph()
        run = p.add_run(f"{label}: ")
        run.bold = True
        p.add_run(str(jd_payload.get(key, "")))

    doc.add_heading("Full Job Description", level=2)
    for line in str(jd_payload.get("jd_text", "")).splitlines():
        if line.strip():
            doc.add_paragraph(line.strip())
    doc.save(str(final_path))
    return final_path


def write_tailored_resume_files(
    docx_target: Path,
    pdf_target: Path,
    resume: ResumeSectionDoc,
) -> tuple[Path, Path]:
    """Generate ATS-safe tailored resume DOCX and PDF with Markdown fallback."""
    docx_path = non_overwriting_path(docx_target)
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)

    doc.add_heading(resume.full_name, level=1)
    doc.add_paragraph(resume.contact_line)
    if resume.headline:
        p = doc.add_paragraph()
        r = p.add_run(resume.headline)
        r.bold = True

    doc.add_heading("Summary", level=2)
    doc.add_paragraph(resume.summary)

    doc.add_heading("Skills", level=2)
    doc.add_paragraph(", ".join(resume.skills))

    doc.add_heading("Experience", level=2)
    blocks: list[tuple[str, str]] = [
        ("b", resume.contact_line),
        ("b", resume.headline),
        ("h", "Summary"),
        ("b", resume.summary),
        ("h", "Skills"),
        ("b", ", ".join(resume.skills)),
        ("h", "Experience"),
    ]
    for exp in resume.experience:
        header = " | ".join(
            str(p) for p in [exp.get("title"), exp.get("employer"), exp.get("location")] if p
        )
        dates = " - ".join(str(d) for d in [exp.get("start"), exp.get("end")] if d)
        full_header = f"{header} ({dates})" if dates and header else (header or dates)
        if full_header:
            p = doc.add_paragraph()
            p.add_run(full_header).bold = True
            blocks.append(("b", full_header))
        for bullet in exp.get("bullets", []):
            doc.add_paragraph(str(bullet), style="List Bullet")
            blocks.append(("b", f"• {bullet}"))

    if resume.projects:
        doc.add_heading("Projects", level=2)
        blocks.append(("h", "Projects"))
        for proj in resume.projects:
            line = f"{proj.get('name', '')}: {proj.get('outcome', '')}"
            doc.add_paragraph(line, style="List Bullet")
            blocks.append(("b", f"• {line}"))

    if resume.education:
        doc.add_heading("Education", level=2)
        blocks.append(("h", "Education"))
        for edu in resume.education:
            doc.add_paragraph(edu)
            blocks.append(("b", edu))

    if resume.certifications:
        doc.add_heading("Certifications", level=2)
        blocks.append(("h", "Certifications"))
        for cert in resume.certifications:
            doc.add_paragraph(cert)
            blocks.append(("b", cert))

    doc.save(str(docx_path))

    try:
        pdf_path = _write_pdf_lines(pdf_target, resume.full_name, blocks)
    except Exception as exc:
        logger.warning("PDF generation failed (%s); writing Markdown fallback.", exc)
        md_fallback = non_overwriting_path(pdf_target.with_suffix(".md"))
        md_fallback.write_text(resume.to_plain_text(), encoding="utf-8")
        pdf_path = md_fallback

    return docx_path, pdf_path


def write_cover_letter_files(
    docx_target: Path,
    pdf_target: Path,
    title: str,
    body_text: str,
) -> tuple[Path, Path]:
    """Generate Cover Letter DOCX and PDF."""
    docx_path = non_overwriting_path(docx_target)
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()
    for para in body_text.split("\n\n"):
        if para.strip():
            doc.add_paragraph(para.strip())
    doc.save(str(docx_path))

    blocks = [("b", para.strip()) for para in body_text.split("\n\n") if para.strip()]
    pdf_path = _write_pdf_lines(pdf_target, title, blocks)
    return docx_path, pdf_path


def write_cover_sheet_pdf(
    pdf_target: Path,
    full_name: str,
    headline: str,
    contact_line: str,
    value_statement: str,
    core_expertise: list[str],
    achievements: list[str],
    current_role_snapshot: str,
    certifications: list[str],
    availability: str,
) -> Path:
    """Generate a clean one-page Profile Cover Sheet PDF (no photos)."""
    blocks: list[tuple[str, str]] = [
        ("b", headline),
        ("b", contact_line),
        ("h", "Executive Value Proposition"),
        ("b", value_statement),
        ("h", "Core Expertise"),
        ("b", " | ".join(core_expertise)),
        ("h", "Headline Achievements"),
        *[("b", f"• {ach}") for ach in achievements[:5]],
        ("h", "Current Leadership Snapshot"),
        ("b", current_role_snapshot),
        ("h", "Key Certifications"),
        ("b", ", ".join(certifications) if certifications else "Verified on resume"),
        ("h", "Availability"),
        ("b", availability),
    ]
    return _write_pdf_lines(pdf_target, f"{full_name} — Profile Cover Sheet", blocks)
