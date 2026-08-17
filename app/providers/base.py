"""Shared provider interface.

Every job-source integration (ATS API or a scraper) implements BaseProvider.
A provider's `status` is an honest declaration of how reliable it is:

    ACTIVE          - implemented against a real, documented data source.
    LIMITED_SUPPORT - implemented, but fragile/best-effort (page-layout
                       dependent scraping, or requires manual config).
    NOT_IMPLEMENTED - no working implementation yet. Returns an empty
                       result set and says so; never fabricates jobs.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ProviderStatus:
    ACTIVE = "ACTIVE"
    LIMITED_SUPPORT = "LIMITED_SUPPORT"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    USER_ACTION_REQUIRED = "USER_ACTION_REQUIRED"


class RawJobPosting(BaseModel):
    """Normalized shape every provider must produce."""

    source: str
    source_job_id: str = ""
    company: str
    title: str
    location: Optional[str] = None
    country: Optional[str] = None  # set from the posting's location during discover; never assumed
    description: str = ""
    requirements: Optional[str] = None
    url: str
    canonical_application_url: Optional[str] = None
    date_posted: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    currency: Optional[str] = None
    remote_status: Optional[str] = None


class ProviderResult(BaseModel):
    provider: str
    status: str
    jobs: list[RawJobPosting] = Field(default_factory=list)
    message: str = ""


class BaseProvider:
    name: str = "base"
    status: str = ProviderStatus.NOT_IMPLEMENTED

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        """Return matching jobs for the configured target roles.

        Implementations must respect settings['request_delay_seconds'] and
        settings['max_jobs_per_provider'], and must never attempt to defeat
        CAPTCHA/bot-detection - if one is hit, stop and return
        ProviderStatus.USER_ACTION_REQUIRED with an explanatory message.
        """
        return ProviderResult(
            provider=self.name,
            status=ProviderStatus.NOT_IMPLEMENTED,
            jobs=[],
            message=f"{self.name} provider is not implemented yet.",
        )


def per_company_cap(max_jobs: int, num_companies: int, floor: int = 15) -> int:
    """Split a provider's total job budget fairly across its companies.

    Without this, a plain "stop once len(jobs) >= max_jobs" break (checked
    company-by-company, in list order) lets whichever company comes first
    in config/companies.json with enough matching postings consume the
    entire provider budget, starving every company after it - e.g. a
    500-posting company at the top of the list silently squeezes out a
    12-posting company appended at the bottom. Each company instead gets an
    even share of the budget (at least `floor`, so small lists don't get
    starved down to near-zero either).
    """
    if num_companies <= 0:
        return max_jobs
    return max(floor, max_jobs // num_companies)


def title_matches_roles(title: str, role_keywords: list[str], min_ratio: int = 70) -> bool:
    """Loose match of a job title against the configured target roles."""
    from rapidfuzz import fuzz

    t = (title or "").lower()
    for role in role_keywords:
        role_l = role.lower()
        if role_l in t or fuzz.partial_ratio(role_l, t) >= min_ratio:
            return True
    return False
