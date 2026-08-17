"""Canonical screening-question matching and answer resolution.

Loads config/canonical_questions.json (question-variant -> canonical key)
and matches an arbitrary form label against it with fuzzy matching, so
"Will you now or in the future require sponsorship?" and "Do you require
employment visa sponsorship?" resolve to the same canonical_key
(require_sponsorship). If nothing matches confidently, the question is
UNKNOWN_QUESTION - the caller must never guess an answer for it.

resolve_answer() enforces where each canonical key's value is allowed to
come from: LOCKED fields only from config/profile.json or
config/answers.json (never AI-generated), demographic fields require an
explicit non-null value the user set themselves, contextual fields are
handed back to the caller (e.g. cover_letter generator) to fill from real
resume content.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from rapidfuzz import fuzz

from app.utils.paths import CANONICAL_QUESTIONS_PATH

# canonical keys that map 1:1 onto a config/profile.json field
PROFILE_BACKED_KEYS = {
    "require_sponsorship": "require_sponsorship",
    "us_citizen": "us_citizen",
    "authorized_to_work_in_us": "authorized_to_work_in_us",
    "eu_citizen": "eu_citizen",
    "authorized_to_work_in_eu": "authorized_to_work_in_eu",
    "willing_to_relocate": "willing_to_relocate",
}

UNKNOWN_QUESTION = "UNKNOWN_QUESTION"


def load_canonical_questions(path: Optional[Path] = None) -> dict:
    path = path or CANONICAL_QUESTIONS_PATH
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def match_question(label: str, canonical: Optional[dict] = None, threshold: int = 80) -> tuple[Optional[str], dict]:
    """Fuzzy-match a form label against known question variants.
    Returns (canonical_key, info) or (None, {}) if nothing matched confidently."""
    canonical = canonical if canonical is not None else load_canonical_questions()
    if not label or not label.strip():
        return None, {}

    best_key, best_score = None, 0
    for key, info in canonical.items():
        if key.startswith("_"):
            continue
        for variant in info.get("variants", []):
            score = fuzz.token_sort_ratio(label.lower(), variant.lower())
            if score > best_score:
                best_score, best_key = score, key

    if best_key is not None and best_score >= threshold:
        return best_key, canonical[best_key]
    return None, {}


def resolve_answer(
    canonical_key: str,
    info: dict,
    profile: dict,
    answers: dict,
) -> tuple[str, Any]:
    """Returns (resolution, value).

    resolution is one of:
      LOCKED_FROM_PROFILE   - value came verbatim from config/profile.json
      LOCKED_FROM_ANSWERS   - value came verbatim from config/answers.json
      CONTEXTUAL            - caller must fill this from real resume content
      USER_ACTION_REQUIRED  - sensitive/demographic field with no answer configured
      UNKNOWN_QUESTION      - no safe source of truth for this question
    """
    if info.get("locked"):
        profile_field = PROFILE_BACKED_KEYS.get(canonical_key)
        if profile_field and profile_field in profile:
            return "LOCKED_FROM_PROFILE", profile[profile_field]

        if info.get("demographic"):
            eeo = (answers or {}).get("eeo", {}) or {}
            value = eeo.get(canonical_key)
            if value is None:
                return "USER_ACTION_REQUIRED", None
            return "LOCKED_FROM_ANSWERS", value

        if canonical_key in (answers or {}):
            return "LOCKED_FROM_ANSWERS", answers[canonical_key]

        return UNKNOWN_QUESTION, None

    if info.get("contextual"):
        return "CONTEXTUAL", None

    if canonical_key in (answers or {}):
        return "LOCKED_FROM_ANSWERS", answers[canonical_key]

    return UNKNOWN_QUESTION, None
