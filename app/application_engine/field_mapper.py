"""Maps a detected field's label to a canonical field key.

Three risk tiers (per project spec section 17):
  LOW_RISK    - name/email/phone/links/location/resume upload: auto-fillable
                from config/profile.json.
  LOCKED_FACT - citizenship/work authorization/sponsorship/relocation:
                filled ONLY from config/profile.json, verbatim, never
                inferred or reworded.
  CONTEXTUAL  - open-ended "why do you want to work here" style questions:
                may be AI-assisted, but only from real resume/profile data.

Anything that doesn't match a known pattern is UNKNOWN and the application
engine must stop rather than guess.
"""
from __future__ import annotations

import re
from typing import Optional

from rapidfuzz import fuzz, process

FIELD_PATTERNS: dict[str, list[str]] = {
    "first_name": [r"first\s*name", r"given\s*name"],
    "last_name": [r"last\s*name", r"surname", r"family\s*name"],
    "full_name": [r"^full\s*name$", r"^name$"],
    "email": [r"e-?mail"],
    "phone": [r"phone", r"mobile", r"telephone"],
    "location": [r"^location$", r"\bcity\b", r"current\s*location", r"address"],
    "country": [r"^country$", r"country\s*of\s*residence"],
    "linkedin": [r"linkedin"],
    "github": [r"github"],
    "portfolio": [r"portfolio", r"website", r"personal\s*site"],
    "resume": [r"r[ée]sum[ée]", r"\bcv\b"],
    "cover_letter": [r"cover\s*letter"],
    "us_citizen": [r"\bcitizen"],
    "work_authorization": [r"authorized\s+to\s+work", r"work\s+authorization", r"legally\s+authorized"],
    "sponsorship": [r"sponsor"],
    "relocation": [r"relocat"],
    "salary_expectation": [r"salary", r"compensation\s*expectation", r"desired\s*pay"],
    "gender": [r"^gender$", r"gender\s*identity"],
    "race_ethnicity": [r"\brace\b", r"ethnicity"],
    "veteran_status": [r"veteran"],
    "disability_status": [r"disability"],
    "how_did_you_hear": [r"how did you hear", r"referral\s*source"],
}

LOW_RISK_FIELDS = {
    "first_name", "last_name", "full_name", "email", "phone", "location", "country",
    "linkedin", "github", "portfolio", "resume",
}
LOCKED_FACT_FIELDS = {"us_citizen", "work_authorization", "sponsorship", "relocation"}
DEMOGRAPHIC_FIELDS = {"gender", "race_ethnicity", "veteran_status", "disability_status"}
CONTEXTUAL_FIELDS = {"cover_letter"}


def map_field(label: str, fuzzy_threshold: int = 88) -> Optional[str]:
    if not label:
        return None
    normalized = label.strip().lower()

    for key, patterns in FIELD_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, normalized):
                return key

    # Fuzzy fallback for labels phrased unusually (e.g. "Where are you based?")
    match = process.extractOne(normalized, list(FIELD_PATTERNS.keys()), scorer=fuzz.WRatio)
    if match and match[1] >= fuzzy_threshold:
        return match[0]
    return None


def risk_tier(canonical_key: str) -> str:
    if canonical_key in LOW_RISK_FIELDS:
        return "LOW_RISK"
    if canonical_key in LOCKED_FACT_FIELDS:
        return "LOCKED_FACT"
    if canonical_key in DEMOGRAPHIC_FIELDS:
        return "DEMOGRAPHIC"
    if canonical_key in CONTEXTUAL_FIELDS:
        return "CONTEXTUAL"
    return "UNKNOWN"
