"""Turns a real resume file (PDF/DOCX/TXT/MD) into a reviewable DRAFT for
config/profile.json and resumes/master_resume.json.

This is deliberately an ASSISTIVE extractor, not an autofill: text
extraction cannot reliably tell a job title from a bullet point, or a
graduation year from a phone number, and this project's hard rule is that
nothing about the user is ever fabricated or silently guessed. So:

  - Contact fields (email/phone/LinkedIn/GitHub/a generic portfolio URL)
    are extracted with regex, because that's literally copying text that's
    already there, not inventing anything.
  - A name guess comes from the first line, but is clearly labeled a guess.
  - Skills are extracted as CANDIDATES (split from a detected "Skills"-like
    section), not written into the final skills list unreviewed.
  - Education/experience/projects are never auto-structured into
    {company, title, dates, bullets} - that requires judgment text
    extraction can't safely automate. Instead, the raw text of each
    detected resume section is preserved verbatim (in
    `_raw_extracted_sections` / `_experience_blocks` / `_education_blocks`)
    so a human can quickly copy-paste-correct it into the real fields.
  - The four LOCKED eligibility facts (require_sponsorship,
    authorized_to_work_in_us, us_citizen, willing_to_relocate) are never
    extracted at all - resumes essentially never state these, and guessing
    them is exactly the kind of fabrication this project refuses to do.

Nothing produced here is read by discover/analyze/apply - only
config/profile.json is. The draft must be reviewed and copied over by hand.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".rtf"}

# Legacy binary .doc (pre-2007 Word format) has no reliable pure-Python
# parser without a much heavier dependency (e.g. a real Word install via
# COM, or antiword). Rather than silently mis-parsing it or adding a heavy
# native dependency, this is called out explicitly so the user can convert
# it (Word/LibreOffice: Save As -> .docx or .pdf) instead of getting a
# confusing generic error.
LEGACY_DOC_EXTENSIONS = {".doc"}


def _strip_rtf(raw: str) -> str:
    """Minimal RTF-to-text conversion: no external dependency, deliberately
    simple. Strips control words/groups and unescapes the handful of
    control characters resumes actually use. Good enough for contact-field
    regex extraction and section splitting; not a full RTF renderer."""
    text = raw
    # Drop \*\... destination groups, plus the common non-body-text groups
    # that don't use the \* marker (font/color tables, document info) -
    # these routinely appear near the top of real RTF exports and would
    # otherwise leak font/author names into the extracted "body" text.
    # Handles up to one level of nested braces, which covers real-world
    # fonttbl/colortbl/info groups.
    text = re.sub(r"\{\\\*[^{}]*\}", " ", text)
    for destination in ("fonttbl", "colortbl", "stylesheet", "info"):
        text = re.sub(r"\{\\" + destination + r"(?:[^{}]|\{[^{}]*\})*\}", " ", text)
    # Unescape RTF's own escapes for backslash/braces before stripping control words.
    text = text.replace(r"\\", "\uE000").replace(r"\{", "\uE001").replace(r"\}", "\uE002")
    text = re.sub(r"\\par[d]?\b", "\n", text)
    text = re.sub(r"\\tab\b", "\t", text)
    text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)  # control words
    text = text.replace("{", "").replace("}", "")
    text = text.replace("\uE000", "\\").replace("\uE001", "{").replace("\uE002", "}")
    return text

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(\+?\d{1,3}[\s.\-]?)?\(?\d{2,4}\)?[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}")
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?", re.IGNORECASE)
GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9\-_]+/?", re.IGNORECASE)
GENERIC_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?[A-Za-z0-9\-]+\.[A-Za-z]{2,}(?:/[A-Za-z0-9\-_./?=&%]*)?")

SECTION_HEADING_PATTERNS: dict[str, list[str]] = {
    "summary": [r"^summary$", r"^objective$", r"^profile$", r"^about$"],
    "education": [r"^education$", r"^academic\s+background$"],
    "experience": [
        r"^(work\s+)?experience$", r"^professional\s+experience$",
        r"^employment\s+history$", r"^work\s+history$",
    ],
    "skills": [
        r"^(technical\s+)?skills$", r"^skills\s*(&|and)\s*technologies$",
        r"^core\s+competencies$", r"^technologies$",
    ],
    "projects": [r"^projects$", r"^personal\s+projects$", r"^selected\s+projects$"],
    "certifications": [r"^certifications?$", r"^licenses?\s*(&|and)?\s*certifications?$"],
}


class UnsupportedResumeFormat(ValueError):
    pass


class EmptyExtractionError(ValueError):
    """Raised when text extraction succeeded technically but produced
    (near-)nothing - typically a scanned/image-only PDF, which this
    extractor cannot OCR."""


def extract_text(path: Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages)

    elif suffix == ".docx":
        import docx

        doc = docx.Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text:
                        parts.append(cell.text)
        text = "\n".join(parts)

    elif suffix in (".txt", ".md"):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="latin-1")

    elif suffix == ".rtf":
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = path.read_text(encoding="latin-1")
        text = _strip_rtf(raw)

    elif suffix in LEGACY_DOC_EXTENSIONS:
        raise UnsupportedResumeFormat(
            "Legacy .doc (pre-2007 Word) files can't be parsed without a much heavier "
            "dependency. Please re-save it as .docx or .pdf (Word/LibreOffice: File -> "
            "Save As) and upload that instead."
        )

    else:
        raise UnsupportedResumeFormat(
            f"Unsupported resume format {suffix!r}. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )

    if len(text.strip()) < 20:
        raise EmptyExtractionError(
            f"Almost no text could be extracted from {path.name}. If this is a scanned/image-based "
            "PDF, text extraction (and this tool) can't read it - OCR is not implemented. "
            "Try exporting/saving the resume as a text-based PDF or DOCX instead."
        )
    return text


def _extract_contact_fields(text: str) -> dict:
    email_match = EMAIL_RE.search(text)
    linkedin_match = LINKEDIN_RE.search(text)
    github_match = GITHUB_RE.search(text)

    # Blank out the email match before hunting for a portfolio URL - the
    # local part of an address (e.g. "jane.doe" in jane.doe@example.com)
    # otherwise matches the same "word.word"-shaped URL regex.
    url_search_text = text
    if email_match:
        start, end = email_match.span()
        url_search_text = text[:start] + (" " * (end - start)) + text[end:]

    portfolio = None
    for match in GENERIC_URL_RE.finditer(url_search_text):
        url = match.group(0)
        low = url.lower()
        if "linkedin.com" in low or "github.com" in low or "@" in url:
            continue
        portfolio = url
        break

    phone = None
    for match in PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if 7 <= len(digits) <= 15:
            phone = match.group(0).strip()
            break

    first_name_guess, last_name_guess = "", ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if EMAIL_RE.search(line) or PHONE_RE.search(line):
            break
        if len(line) <= 60 and 1 <= len(line.split()) <= 5 and not any(ch.isdigit() for ch in line):
            words = line.split()
            first_name_guess = words[0]
            last_name_guess = " ".join(words[1:]) if len(words) > 1 else ""
        break

    return {
        "email": email_match.group(0) if email_match else "",
        "phone": phone or "",
        "linkedin": linkedin_match.group(0) if linkedin_match else "",
        "github": github_match.group(0) if github_match else "",
        "portfolio": portfolio or "",
        "first_name_guess": first_name_guess,
        "last_name_guess": last_name_guess,
    }


def _matches_heading(line: str) -> Optional[str]:
    candidate = line.strip().rstrip(":").lower()
    if not candidate or len(candidate) > 40:
        return None
    for section, patterns in SECTION_HEADING_PATTERNS.items():
        for pattern in patterns:
            if re.match(pattern, candidate):
                return section
    return None


def split_sections(text: str) -> dict[str, str]:
    """Best-effort split of resume text into named sections based on
    common heading lines. Lines before the first recognized heading are
    kept under 'header' (usually contact info / summary)."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        heading = _matches_heading(line)
        if heading:
            current = heading
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def _split_blocks(section_text: str) -> list[str]:
    """Split a section's raw text into blank-line-separated blocks - a
    rough proxy for "one entry per block" (one job, one degree, ...)."""
    if not section_text:
        return []
    blocks = re.split(r"\n\s*\n", section_text)
    return [b.strip() for b in blocks if b.strip()]


def _extract_skill_candidates(skills_section_text: str) -> list[str]:
    if not skills_section_text:
        return []
    tokens = re.split(r"[,•|;\n]+", skills_section_text)
    candidates = []
    seen = set()
    for token in tokens:
        cleaned = token.strip(" \t-*•")
        if not cleaned or len(cleaned) > 40:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        candidates.append(cleaned)
    return candidates


def build_profile_draft(text: str, source_file: str) -> dict:
    contact = _extract_contact_fields(text)
    sections = split_sections(text)
    skills = _extract_skill_candidates(sections.get("skills", ""))

    return {
        "_generated_by": "cv_importer",
        "_source_file": source_file,
        "_generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "_instructions": [
            "DRAFT ONLY. Extracted automatically and WILL contain mistakes - review every "
            "field below, then copy the corrected content into config/profile.json. Nothing "
            "here is read by discover/analyze/apply until you do that.",
            "first_name/last_name are a guess from the first line of the document - verify them.",
            "education/experience/projects were intentionally left EMPTY - see "
            "_education_blocks/_experience_blocks/_raw_extracted_sections below for the raw "
            "text to manually restructure into real entries. Automatically guessing which line "
            "is a company vs. a bullet point is unreliable enough that this tool refuses to do it.",
            "skills is a candidate list split from a detected Skills section - remove anything "
            "wrong, it is NOT a verified list.",
            "require_sponsorship / authorized_to_work_in_us / us_citizen / willing_to_relocate "
            "are left as null on purpose - resumes don't state these and this tool will not guess. "
            "Set them yourself.",
        ],

        "first_name": contact["first_name_guess"],
        "last_name": contact["last_name_guess"],
        "email": contact["email"],
        "phone": contact["phone"],
        "country": "",
        "city": "",
        "linkedin": contact["linkedin"],
        "github": contact["github"],
        "portfolio": contact["portfolio"],

        "require_sponsorship": None,
        "authorized_to_work_in_us": None,
        "us_citizen": None,
        "willing_to_relocate": None,

        "education": [],
        "experience": [],
        "skills": skills,
        "projects": [],

        "preferred_roles": [],
        "preferred_locations": [],
        "minimum_salary": None,

        "_education_blocks": _split_blocks(sections.get("education", "")),
        "_experience_blocks": _split_blocks(sections.get("experience", "")),
        "_projects_blocks": _split_blocks(sections.get("projects", "")),
        "_raw_extracted_sections": sections,
    }


def build_master_resume_draft(text: str, source_file: str) -> dict:
    sections = split_sections(text)
    skills = _extract_skill_candidates(sections.get("skills", ""))

    return {
        "_generated_by": "cv_importer",
        "_source_file": source_file,
        "_generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "_instructions": [
            "DRAFT ONLY - see config/profile_draft.json (generated alongside this file) for the "
            "same review instructions. This file only adds resume-tailoring metadata on top of "
            "real content; contact info always comes from config/profile.json regardless of what "
            "ends up here.",
        ],

        "summary_variants": {"embedded": "", "robotics": "", "electrical": "", "controls": ""},
        "education": [],
        "experience": [],
        "skills": skills,
        "projects": [],

        "_education_blocks": _split_blocks(sections.get("education", "")),
        "_experience_blocks": _split_blocks(sections.get("experience", "")),
        "_projects_blocks": _split_blocks(sections.get("projects", "")),
        "_raw_extracted_sections": sections,
    }
