"""0-100 match scoring.

Weights (sum to 100), per the project spec:
    technical skill match   30
    experience match        15
    job level match         15
    visa sponsorship        20
    education match          5
    location/relocation      5
    role preference          10

Hard rejections (rejection.py) run before this and short-circuit to
ARCHIVED - this module assumes the job has already survived that check.
Senior/Staff/Principal/Lead roles and >=8 years experience requirements are
not hard-rejected, but are scored very low per the spec.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.utils.text import extract_experience_years, guess_job_level

WEIGHTS = {
    "technical_skill": 30,
    "experience": 15,
    "job_level": 15,
    "visa_sponsorship": 20,
    "education": 5,
    "location": 5,
    "role_preference": 10,
}

VISA_SCORE_MAP = {
    "CONFIRMED": 1.0,
    "LIKELY": 0.75,
    "UNKNOWN": 0.4,
    "UNLIKELY": 0.15,
    "NO": 0.0,
}

DEPRIORITIZED_LEVELS = {"SENIOR", "STAFF", "PRINCIPAL", "LEAD"}
HEAVY_EXPERIENCE_PENALTY_YEARS = 8


class MatchResult(BaseModel):
    score: int = 0
    sub_scores: dict[str, float] = Field(default_factory=dict)
    positives: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    recommendation: str = "SKIP"


def _year_from_date_string(value: str) -> int | None:
    if not value:
        return None
    if re.search(r"present|current|now", value, re.IGNORECASE):
        return datetime.now().year
    match = re.search(r"(19|20)\d{2}", value)
    return int(match.group(0)) if match else None


def estimate_total_experience_years(profile: dict) -> float | None:
    """Best-effort estimate of total professional experience from the
    profile's own experience entries (never fabricated - derived only from
    what the user put in profile.json)."""
    entries = profile.get("experience") or []
    if not entries:
        return None
    total = 0.0
    counted = 0
    for entry in entries:
        start = _year_from_date_string(entry.get("start_date", ""))
        end = _year_from_date_string(entry.get("end_date", ""))
        if start and end and end >= start:
            total += (end - start)
            counted += 1
    if counted == 0:
        return None
    return total


def _skill_match_score(job_text: str, skills: list[str]) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    if not skills:
        risks.append("Profile has no skills listed - technical match could not be evaluated.")
        return 0.5, positives, risks

    text_lower = job_text.lower()
    matched = [s for s in skills if s.lower() in text_lower]
    ratio = len(matched) / len(skills)
    if matched:
        shown = ", ".join(matched[:6])
        positives.append(f"Matched skills: {shown}")
    else:
        risks.append("None of the profile's listed skills were found in the job description.")
    return ratio, positives, risks


def _experience_match_score(
    profile_years: float | None, exp_min: int | None, exp_max: int | None
) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    if exp_min is None:
        risks.append("Job description does not state a clear years-of-experience requirement.")
        return 0.6, positives, risks

    if profile_years is None:
        risks.append("Profile experience entries have no parseable dates - experience match could not be evaluated.")
        return 0.5, positives, risks

    if profile_years >= exp_min:
        positives.append(f"Experience requirement ({exp_min}+ yrs) is met by profile (~{profile_years:.0f} yrs).")
        return 1.0, positives, risks

    gap = exp_min - profile_years
    if gap >= 3:
        risks.append(f"Job requires {exp_min}+ years; profile shows ~{profile_years:.0f} years - large gap.")
        return 0.1, positives, risks

    risks.append(f"Job requires {exp_min}+ years; profile shows ~{profile_years:.0f} years.")
    return max(0.0, 1 - gap * 0.3), positives, risks


def _job_level_score(job_level: str, exp_min: int | None) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    level = job_level or "UNKNOWN"

    score_map = {"ENTRY": 1.0, "MID": 0.75, "UNKNOWN": 0.65, "SENIOR": 0.35, "STAFF": 0.1, "PRINCIPAL": 0.1, "LEAD": 0.15}
    score = score_map.get(level, 0.5)

    if level == "ENTRY":
        positives.append("Entry-level / new-grad compatible role.")
    elif level in DEPRIORITIZED_LEVELS:
        risks.append(f"Job level is {level.title()} - deprioritized by default for an early-career profile.")

    if exp_min is not None and exp_min >= HEAVY_EXPERIENCE_PENALTY_YEARS:
        score = min(score, 0.08)
        risks.append(f"Role requires {exp_min}+ years of experience - very low fit for an early-career profile.")

    return score, positives, risks


def _visa_score(sponsorship_status: str, require_sponsorship: bool) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    if not require_sponsorship:
        return 1.0, positives, risks

    score = VISA_SCORE_MAP.get(sponsorship_status, 0.4)
    if sponsorship_status == "CONFIRMED":
        positives.append("Sponsorship explicitly confirmed for this role.")
    elif sponsorship_status == "LIKELY":
        positives.append("Sponsorship likely (employer history and/or posting language).")
    elif sponsorship_status == "UNKNOWN":
        risks.append("Sponsorship not explicitly stated in this posting.")
    elif sponsorship_status == "UNLIKELY":
        risks.append("Sponsorship language is ambiguous/contradictory in this posting.")
    return score, positives, risks


def _education_score(profile_education: list[dict], job_text: str) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    if not profile_education:
        return 0.6, positives, risks

    text_lower = job_text.lower()
    matched_any = False
    for edu in profile_education:
        field = (edu.get("field_of_study") or "").strip()
        if field and field.lower() in text_lower:
            matched_any = True
            positives.append(f"Education field ({field}) referenced in the job description.")
            break
    if not matched_any:
        risks.append("Could not confirm the job description references profile's field of study.")
        return 0.5, positives, risks
    return 1.0, positives, risks


def _location_score(
    job_location: str | None, remote_status: str | None,
    preferred_locations: list[str], willing_to_relocate: bool,
) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    if remote_status and "remote" in remote_status.lower():
        positives.append("Remote-eligible role.")
        return 1.0, positives, risks

    if job_location and preferred_locations:
        for loc in preferred_locations:
            if fuzz.partial_ratio(loc.lower(), job_location.lower()) >= 85:
                positives.append(f"Location ({job_location}) matches a preferred location.")
                return 1.0, positives, risks

    if willing_to_relocate:
        return 0.8, positives, risks

    if not job_location:
        return 0.5, positives, risks

    risks.append(f"Location ({job_location}) is not a preferred location and profile is not open to relocation.")
    return 0.3, positives, risks


def _role_preference_score(title: str, preferred_roles: list[str]) -> tuple[float, list[str], list[str]]:
    positives, risks = [], []
    if not preferred_roles:
        return 0.6, positives, risks

    best = max((fuzz.token_sort_ratio(title.lower(), role.lower()) for role in preferred_roles), default=0)
    score = best / 100
    if best >= 70:
        positives.append(f"Title closely matches a preferred role ({best:.0f}% similarity).")
    else:
        risks.append("Title does not closely match any preferred role in the profile.")
    return score, positives, risks


def compute_match(job: dict[str, Any], profile: dict[str, Any]) -> MatchResult:
    """job keys used: title, description, requirements, location,
    remote_status, sponsorship_status, experience_min, experience_max,
    job_level."""
    text = f"{job.get('description', '')}\n{job.get('requirements', '')}"

    exp_min, exp_max = job.get("experience_min"), job.get("experience_max")
    if exp_min is None:
        exp_min, exp_max = extract_experience_years(text)

    job_level = job.get("job_level") or guess_job_level(job.get("title", ""), text)

    profile_years = estimate_total_experience_years(profile)

    skill_ratio, sp, sr = _skill_match_score(text, profile.get("skills", []))
    exp_ratio, ep, er = _experience_match_score(profile_years, exp_min, exp_max)
    level_ratio, lp, lr = _job_level_score(job_level, exp_min)
    visa_ratio, vp, vr = _visa_score(job.get("sponsorship_status", "UNKNOWN"), profile.get("require_sponsorship", True))
    edu_ratio, edp, edr = _education_score(profile.get("education", []), text)
    loc_ratio, locp, locr = _location_score(
        job.get("location"), job.get("remote_status"),
        profile.get("preferred_locations", []), profile.get("willing_to_relocate", False),
    )
    role_ratio, rp, rr = _role_preference_score(job.get("title", ""), profile.get("preferred_roles", []))

    sub_scores = {
        "technical_skill": skill_ratio * WEIGHTS["technical_skill"],
        "experience": exp_ratio * WEIGHTS["experience"],
        "job_level": level_ratio * WEIGHTS["job_level"],
        "visa_sponsorship": visa_ratio * WEIGHTS["visa_sponsorship"],
        "education": edu_ratio * WEIGHTS["education"],
        "location": loc_ratio * WEIGHTS["location"],
        "role_preference": role_ratio * WEIGHTS["role_preference"],
    }
    total = round(sum(sub_scores.values()))
    total = max(0, min(100, total))

    positives = sp + ep + lp + vp + edp + locp + rp
    risks = sr + er + lr + vr + edr + locr + rr

    if total >= 80:
        recommendation = "APPLY"
    elif total >= 60:
        recommendation = "CONSIDER"
    elif total >= 40:
        recommendation = "LOW_PRIORITY"
    else:
        recommendation = "SKIP"

    return MatchResult(
        score=total, sub_scores=sub_scores, positives=positives, risks=risks,
        recommendation=recommendation,
    )


def format_match_summary(job: dict[str, Any], match: MatchResult, sponsorship_confidence: int) -> str:
    lines = [
        f"Company: {job.get('company', '')}",
        f"Role: {job.get('title', '')}",
        f"Location: {job.get('location', 'Unknown')}",
        "",
        f"Match: {match.score}/100",
        "",
        "POSITIVES:",
    ]
    lines += [f"  - {p}" for p in match.positives] or ["  (none identified)"]
    lines += ["", "RISKS:"]
    lines += [f"  - {r}" for r in match.risks] or ["  (none identified)"]
    lines += [
        "",
        "SPONSORSHIP:",
        f"  {job.get('sponsorship_status', 'UNKNOWN')}",
        f"  Confidence: {sponsorship_confidence}%",
        "",
        "RECOMMENDATION:",
        f"  {match.recommendation}",
    ]
    return "\n".join(lines)
