"""Hard rejection rules.

These short-circuit a job straight to ARCHIVED with a rejection_reason,
before match scoring even runs. Kept intentionally narrow and explicit -
per the project rules, mentioning ITAR/EAR/export-control terms alone must
NOT cause a rejection; only an explicit eligibility statement does.
"""
from __future__ import annotations

from typing import Optional, Sequence

_REGION_LABELS = {"US": "the United States", "EU": "the EU"}


def evaluate_hard_rejection(
    profile: dict,
    sponsorship_status: str,
    citizenship_required: bool,
    clearance_required: bool,
    us_persons_only: bool = False,
    eu_citizenship_required: bool = False,
    country_status: str = "UNKNOWN",
    target_regions: Sequence[str] = ("US",),
) -> Optional[str]:
    """Return a human-readable rejection reason, or None if the job should
    proceed to scoring.

    country_status comes from app.utils.geography.classify_location_country
    and is one of 'US' / 'EU' / 'OTHER' / 'UNKNOWN'. target_regions is the
    set of regions in scope (config/settings.json's "target_regions", e.g.
    ["US", "EU"]). A job is only rejected on geography if its country_status
    is a confidently-recognized region ('US', 'EU', or 'OTHER') that isn't
    in target_regions - this is a project-scope rejection (multinational
    employers post plenty of out-of-scope roles on the same board), not an
    eligibility judgment, so it's checked first and worded differently from
    the eligibility reasons below. 'UNKNOWN' is never rejected - only a
    confident classification does.
    """
    if country_status != "UNKNOWN" and country_status not in target_regions:
        regions = " or ".join(_REGION_LABELS.get(r, r) for r in target_regions)
        return f"Job location does not appear to be in {regions} (out of scope for this job agent's current target regions)."

    if citizenship_required and profile.get("us_citizen") is False:
        return "Job explicitly requires US citizenship; profile indicates you are not a US citizen."

    if eu_citizenship_required and profile.get("eu_citizen") is False:
        return "Job explicitly requires EU citizenship; profile indicates you are not an EU citizen."

    if clearance_required:
        return (
            "Job explicitly requires an active security clearance, which in practice "
            "requires US citizenship and an existing clearance - not obtainable via sponsorship."
        )

    if us_persons_only and profile.get("us_citizen") is False and profile.get("authorized_to_work_in_us") is False:
        return (
            "Job is restricted to 'US persons' (export control / ITAR-style restriction) and "
            "profile indicates no existing US work authorization."
        )

    if profile.get("require_sponsorship") and sponsorship_status == "NO":
        return "Employer explicitly states no visa sponsorship, and your profile requires sponsorship."

    return None
