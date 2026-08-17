"""Tailored resume generation.

Hard rule: this module only ever REORDERS or SELECTS SUBSETS of real
content that already exists in resumes/master_resume.json (or, if that
file doesn't exist, config/profile.json). It never invents an employer, a
year, a skill, a technology, or a success metric. "Tailoring" means:

  - putting skills relevant to this job first in the skills list
  - putting each experience entry's most relevant bullets first
  - picking whichever pre-written summary_variant (if any) best fits the
    role's track (embedded/robotics/electrical/controls)

Output goes to outputs/applications/<company>/<job>/ as resume.json
(structured), resume.md (plain rendering), resume.docx, and resume.pdf.
The DOCX/PDF renderers deliberately avoid tables, columns, text boxes,
headers/footers and images - just a single column of real text with
standard heading/bullet styles - because that is what parses reliably in
ATS resume scanners.
"""
from __future__ import annotations

import json
import re
from xml.sax.saxutils import escape as _xml_escape
from pathlib import Path
from typing import Any, Optional

from app.utils.paths import GENERATED_DIR as OUTPUTS_DIR
from app.utils.paths import MASTER_RESUME_PATH
from app.utils.paths import PROFILE_PATH

TRACK_KEYWORDS = {
    "embedded": ["embedded", "firmware", "rtos", "microcontroller", "mcu"],
    "robotics": ["robot", "ros", "slam", "manipulator", "perception", "autonomy"],
    "electrical": ["electrical", "circuit", "pcb", "analog", "power electronics", "schematic"],
    "controls": ["controls", "control system", "plc", "automation", "feedback loop", "servo"],
}


def _slugify(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return value or "unknown"


def load_master_resume() -> dict[str, Any]:
    """Load resumes/master_resume.json. Falls back to synthesizing an
    equivalent structure from config/profile.json (still 100% real data,
    just without per-track summaries/bullet keyword tags)."""
    if MASTER_RESUME_PATH.exists():
        with open(MASTER_RESUME_PATH, encoding="utf-8") as f:
            return json.load(f)

    if not PROFILE_PATH.exists():
        raise FileNotFoundError(
            "Neither user_data/resumes/master_resume.json nor user_data/profile.json exist yet. "
            "Complete onboarding (upload a resume or fill out your profile) in the web app first."
        )
    with open(PROFILE_PATH, encoding="utf-8") as f:
        profile = json.load(f)

    experience = []
    for entry in profile.get("experience", []):
        experience.append({
            "company": entry.get("company", ""),
            "title": entry.get("title", ""),
            "location": entry.get("location", ""),
            "start_date": entry.get("start_date", ""),
            "end_date": entry.get("end_date", ""),
            "bullets": [{"text": b, "keywords": []} for b in entry.get("bullets", [])],
            "technologies": entry.get("technologies", []),
        })

    return {
        "summary_variants": {},
        "education": profile.get("education", []),
        "experience": experience,
        "skills": profile.get("skills", []),
        "projects": profile.get("projects", []),
    }


def _load_profile_contact(profile: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """profile may be pre-loaded and passed in (main.py already loads
    config/profile.json once per command) - only reads the file itself as a
    fallback for direct/standalone callers."""
    if profile is None:
        if not PROFILE_PATH.exists():
            return {}
        with open(PROFILE_PATH, encoding="utf-8") as f:
            profile = json.load(f)
    return {
        "first_name": profile.get("first_name", ""),
        "last_name": profile.get("last_name", ""),
        "email": profile.get("email", ""),
        "phone": profile.get("phone", ""),
        "city": profile.get("city", ""),
        "country": profile.get("country", ""),
        "linkedin": profile.get("linkedin", ""),
        "github": profile.get("github", ""),
        "portfolio": profile.get("portfolio", ""),
    }


def _detect_track(job_title: str, job_text: str) -> Optional[str]:
    text = f"{job_title} {job_text}".lower()
    best_track, best_hits = None, 0
    for track, keywords in TRACK_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in text)
        if hits > best_hits:
            best_track, best_hits = track, hits
    return best_track


def _relevance_score(text: str, keywords: list[str], job_text_lower: str) -> int:
    score = 0
    if text and text.lower() in job_text_lower:
        score += 1
    for kw in keywords:
        if kw and kw.lower() in job_text_lower:
            score += 2
    return score


def tailor_resume(
    master: dict[str, Any], job: dict[str, Any], profile: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    job_text = f"{job.get('title', '')} {job.get('description', '')} {job.get('requirements', '')}"
    job_text_lower = job_text.lower()

    skills = list(master.get("skills", []))
    skills.sort(key=lambda s: (s.lower() not in job_text_lower))

    experience = []
    for entry in master.get("experience", []):
        bullets = list(entry.get("bullets", []))
        bullets_sorted = sorted(
            bullets,
            key=lambda b: -_relevance_score(b.get("text", ""), b.get("keywords", []), job_text_lower),
        )
        new_entry = dict(entry)
        new_entry["bullets"] = [b.get("text", "") for b in bullets_sorted]
        experience.append(new_entry)

    track = _detect_track(job.get("title", ""), job_text)
    summary = ""
    variants = master.get("summary_variants", {}) or {}
    if track and variants.get(track):
        summary = variants[track]

    return {
        "contact": _load_profile_contact(profile),
        "summary": summary,
        "education": master.get("education", []),
        "experience": experience,
        "skills": skills,
        "projects": master.get("projects", []),
        "tailored_for": {"company": job.get("company", ""), "title": job.get("title", "")},
        "detected_track": track,
    }


def render_markdown(tailored: dict[str, Any]) -> str:
    c = tailored.get("contact", {})
    lines = []
    name = f"{c.get('first_name', '')} {c.get('last_name', '')}".strip()
    lines.append(f"# {name or '[Name not set in config/profile.json]'}")

    contact_bits = [c.get("email"), c.get("phone"), f"{c.get('city', '')}, {c.get('country', '')}".strip(", ")]
    contact_bits += [c.get("linkedin"), c.get("github"), c.get("portfolio")]
    contact_line = " | ".join(b for b in contact_bits if b)
    if contact_line:
        lines.append(contact_line)
    lines.append("")

    if tailored.get("summary"):
        lines += ["## Summary", tailored["summary"], ""]

    if tailored.get("skills"):
        lines += ["## Skills", ", ".join(tailored["skills"]), ""]

    if tailored.get("experience"):
        lines.append("## Experience")
        for entry in tailored["experience"]:
            header = f"**{entry.get('title', '')}**, {entry.get('company', '')} — {entry.get('location', '')}"
            dates = f"{entry.get('start_date', '')} – {entry.get('end_date', '')}"
            lines.append(f"{header}  ({dates})")
            for bullet in entry.get("bullets", []):
                if bullet:
                    lines.append(f"- {bullet}")
            techs = entry.get("technologies") or []
            if techs:
                lines.append(f"_Technologies: {', '.join(techs)}_")
            lines.append("")

    if tailored.get("education"):
        lines.append("## Education")
        for edu in tailored["education"]:
            degree = edu.get("degree", "")
            field = edu.get("field_of_study", "")
            school = edu.get("school", "")
            years = f"{edu.get('start_year', '')}–{edu.get('end_year', '')}"
            lines.append(f"- {degree} in {field}, {school} ({years})")
        lines.append("")

    if tailored.get("projects"):
        lines.append("## Projects")
        for proj in tailored["projects"]:
            name = proj.get("name", "")
            desc = proj.get("description", "")
            techs = ", ".join(proj.get("technologies", []))
            lines.append(f"- **{name}**: {desc} ({techs})" if techs else f"- **{name}**: {desc}")
        lines.append("")

    return "\n".join(lines)


def _contact_line(c: dict[str, Any]) -> str:
    bits = [c.get("email"), c.get("phone"), f"{c.get('city', '')}, {c.get('country', '')}".strip(", ")]
    bits += [c.get("linkedin"), c.get("github"), c.get("portfolio")]
    return " | ".join(b for b in bits if b)


def render_docx(tailored: dict[str, Any], out_path: Path) -> Path:
    """Render a single-column, ATS-friendly .docx: no tables, columns, text
    boxes, headers/footers, or images - just real selectable text with
    standard paragraph/list styles, which is what resume parsers rely on."""
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    c = tailored.get("contact", {})
    name = f"{c.get('first_name', '')} {c.get('last_name', '')}".strip() or "[Name not set in config/profile.json]"
    name_para = doc.add_paragraph()
    name_run = name_para.add_run(name)
    name_run.bold = True
    name_run.font.size = Pt(18)

    contact_line = _contact_line(c)
    if contact_line:
        doc.add_paragraph(contact_line)

    def add_heading(text: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text.upper())
        r.bold = True
        r.font.size = Pt(12)

    if tailored.get("summary"):
        add_heading("Summary")
        doc.add_paragraph(tailored["summary"])

    if tailored.get("skills"):
        add_heading("Skills")
        doc.add_paragraph(", ".join(tailored["skills"]))

    if tailored.get("experience"):
        add_heading("Experience")
        for entry in tailored["experience"]:
            header = f"{entry.get('title', '')}, {entry.get('company', '')} — {entry.get('location', '')}"
            dates = f"{entry.get('start_date', '')} – {entry.get('end_date', '')}"
            p = doc.add_paragraph()
            r = p.add_run(header)
            r.bold = True
            p.add_run(f"   ({dates})")
            for bullet in entry.get("bullets", []):
                if bullet:
                    doc.add_paragraph(bullet, style="List Bullet")
            techs = entry.get("technologies") or []
            if techs:
                tp = doc.add_paragraph()
                tr = tp.add_run(f"Technologies: {', '.join(techs)}")
                tr.italic = True

    if tailored.get("education"):
        add_heading("Education")
        for edu in tailored["education"]:
            degree, field, school = edu.get("degree", ""), edu.get("field_of_study", ""), edu.get("school", "")
            years = f"{edu.get('start_year', '')}–{edu.get('end_year', '')}"
            doc.add_paragraph(f"{degree} in {field}, {school} ({years})", style="List Bullet")

    if tailored.get("projects"):
        add_heading("Projects")
        for proj in tailored["projects"]:
            name_ = proj.get("name", "")
            desc = proj.get("description", "")
            techs = ", ".join(proj.get("technologies", []))
            text = f"{name_}: {desc}" + (f" ({techs})" if techs else "")
            doc.add_paragraph(text, style="List Bullet")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def render_pdf(tailored: dict[str, Any], out_path: Path) -> Path:
    """Render a single-column, ATS-friendly .pdf via reportlab - real
    selectable text (not a rasterized image), no tables/columns/graphics."""
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path), pagesize=letter,
        leftMargin=0.75 * inch, rightMargin=0.75 * inch,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle("NameStyle", parent=styles["Title"], fontSize=18, alignment=TA_LEFT,
                                 spaceAfter=2, leading=22)
    contact_style = ParagraphStyle("ContactStyle", parent=styles["Normal"], fontSize=10, spaceAfter=10)
    heading_style = ParagraphStyle("SectionHeading", parent=styles["Heading2"], fontSize=12,
                                    spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10.5, leading=14, spaceAfter=4)
    bullet_style = ParagraphStyle("Bullet", parent=body_style, leftIndent=14, spaceAfter=2)

    e = _xml_escape

    story = []
    c = tailored.get("contact", {})
    name = f"{c.get('first_name', '')} {c.get('last_name', '')}".strip() or "[Name not set in config/profile.json]"
    story.append(Paragraph(e(name), name_style))

    contact_line = _contact_line(c)
    if contact_line:
        story.append(Paragraph(e(contact_line), contact_style))

    if tailored.get("summary"):
        story.append(Paragraph("SUMMARY", heading_style))
        story.append(Paragraph(e(tailored["summary"]), body_style))

    if tailored.get("skills"):
        story.append(Paragraph("SKILLS", heading_style))
        story.append(Paragraph(e(", ".join(tailored["skills"])), body_style))

    if tailored.get("experience"):
        story.append(Paragraph("EXPERIENCE", heading_style))
        for entry in tailored["experience"]:
            header = f"<b>{e(entry.get('title', ''))}, {e(entry.get('company', ''))}</b> — {e(entry.get('location', ''))}"
            dates = f"{e(str(entry.get('start_date', '')))} – {e(str(entry.get('end_date', '')))}"
            story.append(Paragraph(f"{header}&nbsp;&nbsp;({dates})", body_style))
            for bullet in entry.get("bullets", []):
                if bullet:
                    story.append(Paragraph(f"• {e(bullet)}", bullet_style))
            techs = entry.get("technologies") or []
            if techs:
                story.append(Paragraph(f"<i>Technologies: {e(', '.join(techs))}</i>", body_style))
            story.append(Spacer(1, 6))

    if tailored.get("education"):
        story.append(Paragraph("EDUCATION", heading_style))
        for edu in tailored["education"]:
            degree, field, school = edu.get("degree", ""), edu.get("field_of_study", ""), edu.get("school", "")
            years = f"{edu.get('start_year', '')}–{edu.get('end_year', '')}"
            story.append(Paragraph(f"• {e(degree)} in {e(field)}, {e(school)} ({years})", bullet_style))

    if tailored.get("projects"):
        story.append(Paragraph("PROJECTS", heading_style))
        for proj in tailored["projects"]:
            name_ = proj.get("name", "")
            desc = proj.get("description", "")
            techs = ", ".join(proj.get("technologies", []))
            text = f"<b>{e(name_)}</b>: {e(desc)}" + (f" ({e(techs)})" if techs else "")
            story.append(Paragraph(f"• {text}", bullet_style))

    doc.build(story)
    return out_path


def save_tailored_resume(
    job: dict[str, Any],
    master: Optional[dict[str, Any]] = None,
    profile: Optional[dict[str, Any]] = None,
) -> dict[str, Path]:
    master = master or load_master_resume()
    tailored = tailor_resume(master, job, profile=profile)
    markdown = render_markdown(tailored)

    company_slug = _slugify(job.get("company", "unknown"))
    job_slug = _slugify(job.get("title", "unknown"))
    out_dir = OUTPUTS_DIR / company_slug / job_slug
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "resume.json"
    md_path = out_dir / "resume.md"
    json_path.write_text(json.dumps(tailored, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")

    paths: dict[str, Path] = {"json": json_path, "markdown": md_path, "dir": out_dir}

    # DOCX/PDF are best-effort: if python-docx/reportlab aren't installed for
    # some reason, the rest of the pipeline (Markdown/JSON, matching,
    # applying) must keep working rather than hard-failing here.
    try:
        paths["docx"] = render_docx(tailored, out_dir / "resume.docx")
    except Exception:
        pass
    try:
        paths["pdf"] = render_pdf(tailored, out_dir / "resume.pdf")
    except Exception:
        pass

    return paths
