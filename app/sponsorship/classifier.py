"""Visa sponsorship classification.

Classifies a job posting's sponsorship stance from its text, using explicit
phrase matching plus a negation-window check (so "we do provide visa
sponsorship" reads positive and "we are not able to sponsor visas" reads
negative even though both contain "sponsor"). This is deliberately NOT a
blind keyword-presence check - see _find_signals() below.

Employer H-1B filing history (sponsor_history table) is treated as a
secondary, clearly-labeled signal: it can upgrade UNKNOWN to LIKELY, or
nudge confidence, but it never overrides an explicit negative statement in
the specific posting being analyzed, and the reasoning text always makes
clear when a signal came from history rather than from this posting.
"""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

# Phrases that make citizenship/clearance eligibility explicit. Checked
# separately from the general positive/negative sponsorship phrase lists
# because they also set dedicated hard-rejection flags.
CITIZENSHIP_REQUIRED_PATTERNS = [
    r"u\.?s\.?\s*citizenship\s+(is\s+)?required",
    r"u\.?s\.?\s*citizen\s+required",
    r"must\s+be\s+a\s+u\.?s\.?\s*citizen",
    r"must\s+be\s+a\s+united\s+states\s+citizen",
    r"citizenship\s+required\s+for\s+this\s+(role|position)",
]
CLEARANCE_REQUIRED_PATTERNS = [
    r"(active\s+)?security\s+clearance\s+(is\s+)?required",
    r"must\s+(hold|possess|have)\s+(an\s+)?active\s+.{0,20}clearance",
    r"active\s+clearance\s+required",
    r"top\s+secret\s+clearance\s+required",
    r"requires?\s+(an\s+)?active\s+.{0,20}clearance",
]
US_PERSONS_ONLY_PATTERNS = [
    r"u\.?s\.?\s*persons?\s+only",
    r"must\s+be\s+a\s+u\.?s\.?\s*person\b",
]
EU_CITIZENSHIP_REQUIRED_PATTERNS = [
    r"eu\s*citizenship\s+(is\s+)?required",
    r"eu\s*citizen\s+required",
    r"must\s+be\s+an?\s+eu\s+citizen",
    r"must\s+be\s+a\s+citizen\s+of\s+(the\s+)?(eu|european\s+union)",
    r"citizenship\s+of\s+an?\s+eu\s+member\s+state\s+required",
]

NEGATION_TOKENS = {
    "not", "no", "never", "unable", "cannot", "won't", "without", "n't",
    "don't", "doesn't", "isn't", "aren't", "wont", "cant",
}

WEAK_POSITIVE_TERMS = [
    "opt", "stem opt", "international candidates", "international students",
    "new grad", "entry level", "early career",
]


class SponsorshipAnalysis(BaseModel):
    status: str = "UNKNOWN"  # CONFIRMED | LIKELY | UNKNOWN | UNLIKELY | NO
    confidence: int = 0  # 0-100
    citizenship_required: bool = False
    clearance_required: bool = False
    us_persons_only: bool = False
    eu_citizenship_required: bool = False
    reasoning: str = ""
    sources: dict = Field(default_factory=dict)


def _has_negation_before(text_lower: str, match_start: int, window: int = 40) -> bool:
    start = max(0, match_start - window)
    prefix = text_lower[start:match_start]
    words = re.findall(r"[a-z']+", prefix)[-6:]
    return any(w in NEGATION_TOKENS for w in words)


def _find_pattern_matches(text_lower: str, patterns: list[str]) -> list[str]:
    found = []
    for pattern in patterns:
        for m in re.finditer(pattern, text_lower):
            found.append(text_lower[max(0, m.start() - 20): m.end() + 20].strip())
    return found


def _find_signals(text: str, negative_phrases: list[str], positive_phrases: list[str]) -> dict:
    text_lower = text.lower()

    negative_hits: list[str] = []
    for phrase in negative_phrases:
        pattern = r"\b" + re.escape(phrase.lower()) + r"\b"
        for m in re.finditer(pattern, text_lower):
            negative_hits.append(text[max(0, m.start() - 15): m.end() + 15].strip())

    positive_hits: list[str] = []
    for phrase in positive_phrases:
        pattern = r"\b" + re.escape(phrase.lower()) + r"\b"
        for m in re.finditer(pattern, text_lower):
            if _has_negation_before(text_lower, m.start()):
                # e.g. "not able to sponsor" - a positive phrase negated in context
                negative_hits.append(text[max(0, m.start() - 25): m.end() + 15].strip())
            else:
                positive_hits.append(text[max(0, m.start() - 15): m.end() + 15].strip())

    weak_hits = [term for term in WEAK_POSITIVE_TERMS if term in text_lower]

    citizenship_hits = _find_pattern_matches(text_lower, CITIZENSHIP_REQUIRED_PATTERNS)
    clearance_hits = _find_pattern_matches(text_lower, CLEARANCE_REQUIRED_PATTERNS)
    us_persons_hits = _find_pattern_matches(text_lower, US_PERSONS_ONLY_PATTERNS)
    eu_citizenship_hits = _find_pattern_matches(text_lower, EU_CITIZENSHIP_REQUIRED_PATTERNS)

    return {
        "negative": negative_hits,
        "positive": positive_hits,
        "weak_positive": weak_hits,
        "citizenship": citizenship_hits,
        "clearance": clearance_hits,
        "us_persons": us_persons_hits,
        "eu_citizenship": eu_citizenship_hits,
    }


def analyze_sponsorship(
    description: str,
    requirements: str = "",
    sponsor_history_row=None,
    settings: Optional[dict] = None,
) -> SponsorshipAnalysis:
    settings = settings or {}
    negative_phrases = settings.get("negative_sponsorship_phrases", [])
    positive_phrases = settings.get("positive_sponsorship_phrases", [])

    text = f"{description or ''}\n{requirements or ''}"
    signals = _find_signals(text, negative_phrases, positive_phrases)

    citizenship_required = bool(signals["citizenship"])
    clearance_required = bool(signals["clearance"])
    us_persons_only = bool(signals["us_persons"])
    eu_citizenship_required = bool(signals["eu_citizenship"])

    neg_strong = bool(signals["negative"]) or citizenship_required or clearance_required or eu_citizenship_required
    pos_strong = bool(signals["positive"])

    reasoning_parts: list[str] = []

    if neg_strong and pos_strong:
        status, confidence = "UNLIKELY", 45
        reasoning_parts.append(
            "Both positive and negative sponsorship language were found in the posting - "
            "the statement is ambiguous or boilerplate. Read the full posting before relying on this."
        )
    elif neg_strong:
        status, confidence = "NO", 90
        if citizenship_required:
            confidence = 95
            reasoning_parts.append("Posting explicitly requires US citizenship.")
        if clearance_required:
            confidence = max(confidence, 90)
            reasoning_parts.append("Posting explicitly requires an active security clearance.")
        if eu_citizenship_required:
            confidence = max(confidence, 90)
            reasoning_parts.append("Posting explicitly requires EU citizenship.")
        if signals["negative"] and not citizenship_required and not clearance_required and not eu_citizenship_required:
            reasoning_parts.append(f"Explicit no-sponsorship language found: \"{signals['negative'][0]}\"")
    elif pos_strong:
        status, confidence = "CONFIRMED", 85
        reasoning_parts.append(f"Explicit sponsorship language found: \"{signals['positive'][0]}\"")
    elif signals["weak_positive"]:
        status, confidence = "LIKELY", 55
        reasoning_parts.append(
            f"No explicit sponsorship statement, but posting mentions: {', '.join(signals['weak_positive'])}."
        )
    else:
        status, confidence = "UNKNOWN", 20
        reasoning_parts.append("No sponsorship-related language found in the posting text.")

    history_note = "No employer H-1B filing history on file for this company."
    if sponsor_history_row is not None:
        recent = sponsor_history_row["recent_petitions"] if "recent_petitions" in sponsor_history_row.keys() else None
        h1b_history = sponsor_history_row["h1b_history"] if "h1b_history" in sponsor_history_row.keys() else 0
        hist_confidence = sponsor_history_row["confidence"] if "confidence" in sponsor_history_row.keys() else 50
        latest_year = sponsor_history_row["latest_year"] if "latest_year" in sponsor_history_row.keys() else None

        if h1b_history and (recent or 0) > 0:
            history_note = (
                f"Employer has a recorded H-1B filing history ({recent} recent petitions, "
                f"latest year {latest_year}). This is a positive signal about the EMPLOYER in general - "
                f"it does NOT confirm sponsorship for this specific posting."
            )
            if status == "UNKNOWN":
                status = "LIKELY"
                confidence = max(confidence, min(int(hist_confidence or 50), 70))
                reasoning_parts.append(
                    "Upgraded from UNKNOWN based on employer's H-1B history alone - "
                    "not stated explicitly in this posting."
                )
            elif status in ("LIKELY", "CONFIRMED"):
                confidence = min(100, confidence + 8)
                reasoning_parts.append("Employer's H-1B history corroborates this posting's language.")
            elif status == "NO":
                reasoning_parts.append(
                    "Note: employer has sponsored H-1Bs historically, but this specific posting "
                    "explicitly states no sponsorship - the posting-level statement takes priority."
                )
            elif status == "UNLIKELY":
                confidence = min(100, confidence + 5)
        elif h1b_history:
            history_note = "Employer has H-1B history on file, but no recent petition counts recorded."

    confidence = max(0, min(100, confidence))

    sources = {
        "job_description": signals["positive"] + signals["negative"] or ["No explicit sponsorship language detected."],
        "employer_sponsorship_history": history_note,
        "career_faq": "Not checked in this version - would require a dedicated FAQ page crawl.",
        "company_immigration_policy": "Not checked in this version - would require a dedicated policy-page crawl.",
    }

    return SponsorshipAnalysis(
        status=status,
        confidence=confidence,
        citizenship_required=citizenship_required,
        clearance_required=clearance_required,
        us_persons_only=us_persons_only,
        eu_citizenship_required=eu_citizenship_required,
        reasoning=" ".join(reasoning_parts),
        sources=sources,
    )
