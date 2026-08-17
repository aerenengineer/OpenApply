"""Provider registry.

get_enabled_providers() builds provider instances for whatever is listed in
settings' enabled_providers, wired up with the merged company list: the
repo-shipped built-in catalog (data/public/companies_catalog.json - generic,
curated, ships with OpenApply for everyone) plus whatever companies the user
has added themselves via the web UI (user_data/custom_companies.json).
"""
from __future__ import annotations

import json

from app.providers.ashby import AshbyProvider
from app.providers.base import BaseProvider, ProviderResult, ProviderStatus, RawJobPosting
from app.providers.company_careers import CompanyCareersProvider
from app.providers.greenhouse import GreenhouseProvider
from app.providers.indeed import IndeedProvider
from app.providers.lever import LeverProvider
from app.providers.linkedin import LinkedInProvider
from app.providers.smartrecruiters import SmartRecruitersProvider
from app.providers.workday import WorkdayProvider
from app.utils.paths import COMPANY_CATALOG_PATH, CUSTOM_COMPANIES_PATH


def _load_json(path) -> dict:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_companies() -> dict:
    """Merge the built-in catalog with the user's custom companies. Custom
    entries are appended after the catalog; nothing is deduplicated by name
    (a user intentionally re-adding a catalog company with different
    settings, e.g. a narrower category, is allowed to shadow it)."""
    catalog = _load_json(COMPANY_CATALOG_PATH)
    custom = _load_json(CUSTOM_COMPANIES_PATH)

    companies = list(catalog.get("companies", [])) + list(custom.get("companies", []))
    company_careers = list(catalog.get("company_careers", [])) + list(custom.get("company_careers", []))
    # Both example files ship a single blank placeholder entry meant to be
    # filled in by hand, not treated as a real (empty) careers-page target.
    company_careers = [c for c in company_careers if c.get("careers_url")]
    return {"companies": companies, "company_careers": company_careers}


PROVIDER_CLASSES = {
    "greenhouse": lambda companies: GreenhouseProvider(companies.get("companies", [])),
    "lever": lambda companies: LeverProvider(companies.get("companies", [])),
    "ashby": lambda companies: AshbyProvider(companies.get("companies", [])),
    "smartrecruiters": lambda companies: SmartRecruitersProvider(companies.get("companies", [])),
    "company_careers": lambda companies: CompanyCareersProvider(companies.get("company_careers", [])),
    "workday": lambda companies: WorkdayProvider(companies.get("companies", [])),
    "linkedin": lambda companies: LinkedInProvider(),
    "indeed": lambda companies: IndeedProvider(),
}


def get_enabled_providers(settings: dict) -> list[BaseProvider]:
    companies = load_companies()
    enabled = settings.get("enabled_providers", list(PROVIDER_CLASSES.keys()))
    providers = []
    for name in enabled:
        factory = PROVIDER_CLASSES.get(name)
        if factory is None:
            continue
        providers.append(factory(companies))
    return providers


__all__ = [
    "BaseProvider",
    "ProviderResult",
    "ProviderStatus",
    "RawJobPosting",
    "get_enabled_providers",
    "load_companies",
    "PROVIDER_CLASSES",
]
