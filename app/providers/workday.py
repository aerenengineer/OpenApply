"""Workday provider - NOT YET IMPLEMENTED.

Workday careers sites are heavy client-rendered SPAs with a per-tenant
GraphQL-ish JSON API whose shape varies enough between tenants (and changes
often enough) that a reliable generic implementation needs real Playwright
network-interception work against several live tenants. Rather than ship a
guess that silently returns wrong/empty data, this provider honestly
reports NOT_IMPLEMENTED so the rest of the pipeline (and the user) can see
that Workday postings are not being covered yet.

A future implementation should drive app/application_engine/browser.py
against `https://<tenant>.wd*.myworkdayjobs.com/wday/cxs/<tenant>/<board>/jobs`
(discovered via the network tab on a real tenant site) per configured
tenant in config/companies.json.
"""
from __future__ import annotations

from app.providers.base import BaseProvider, ProviderResult, ProviderStatus


class WorkdayProvider(BaseProvider):
    name = "workday"
    status = ProviderStatus.NOT_IMPLEMENTED

    def __init__(self, companies: list[dict] | None = None):
        self.companies = companies or []

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        return ProviderResult(
            provider=self.name,
            status=ProviderStatus.NOT_IMPLEMENTED,
            jobs=[],
            message=(
                "Workday discovery is not implemented yet (tenant JSON APIs vary too "
                "much to support generically without fabricating results). "
                "Use company_careers or greenhouse/lever/ashby/smartrecruiters providers "
                "for now, or add a tenant-specific implementation."
            ),
        )
