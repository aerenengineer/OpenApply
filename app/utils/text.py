"""Small text-processing helpers shared across providers / matching / sponsorship."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")
_EXPERIENCE_RE = re.compile(
    r"(?P<min>\d{1,2})\s*(?:\+|to|-|–)?\s*(?P<max>\d{1,2})?\s*\+?\s*years?",
    re.IGNORECASE,
)


def html_to_text(html: str) -> str:
    """Strip HTML tags/markup down to readable plain text."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text("\n")
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def split_sentences(text: str) -> list[str]:
    if not text:
        return []
    flat = re.sub(r"\s+", " ", text).strip()
    if not flat:
        return []
    return _SENTENCE_SPLIT_RE.split(flat)


def extract_experience_years(text: str) -> tuple[int | None, int | None]:
    """Best-effort extraction of a "X-Y years" / "X+ years" experience
    requirement from free text. Returns (min, max), either possibly None.
    """
    if not text:
        return (None, None)
    match = _EXPERIENCE_RE.search(text)
    if not match:
        return (None, None)
    min_years = int(match.group("min"))
    max_years = match.group("max")
    max_years = int(max_years) if max_years else None
    if max_years is not None and max_years < min_years:
        min_years, max_years = max_years, min_years
    return (min_years, max_years)


def guess_job_level(title: str, description: str = "") -> str:
    """Classify a posting into ENTRY / MID / SENIOR / STAFF / PRINCIPAL / LEAD / UNKNOWN
    based on title keywords (title takes priority over description)."""
    t = (title or "").lower()

    level_keywords = [
        ("PRINCIPAL", ["principal"]),
        ("STAFF", ["staff engineer", "staff "]),
        ("LEAD", ["lead engineer", "team lead", "engineering lead", " lead "]),
        ("SENIOR", ["senior", "sr.", "sr "]),
        ("ENTRY", [
            "entry level", "entry-level", "new grad", "new-grad", "graduate engineer",
            "junior", "jr.", "jr ", "associate engineer", "college hire", "early career",
        ]),
        ("MID", ["mid level", "mid-level", "ii ", " ii", "intermediate"]),
    ]
    for level, keywords in level_keywords:
        for kw in keywords:
            if kw in t:
                return level
    return "UNKNOWN"
