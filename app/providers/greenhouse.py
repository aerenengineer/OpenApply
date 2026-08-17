"""Greenhouse job board provider.

Uses Greenhouse's public, documented job-board JSON API:
    https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true

This is a read-only, unauthenticated, intentionally-public endpoint (it is
what powers every company's embeddable Greenhouse job board widget), so
polling it at a modest rate is not "bypassing" anything. The list of
companies to poll comes from config/companies.json - there is no public
"search all Greenhouse boards" endpoint, so we cannot discover companies,
only poll ones the user has configured.
"""
from __future__ import annotations

import time

import httpx

from app.providers.base import (
    BaseProvider,
    ProviderResult,
    ProviderStatus,
    RawJobPosting,
    per_company_cap,
    title_matches_roles,
)
from app.utils.logger import get_logger, log_action
from app.utils.text import html_to_text

logger = get_logger(__name__)

API_URL = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"


class GreenhouseProvider(BaseProvider):
    name = "greenhouse"
    status = ProviderStatus.ACTIVE

    def __init__(self, companies: list[dict]):
        # Only companies that declared a greenhouse_token are relevant here.
        self.companies = [c for c in companies if c.get("greenhouse_token")]

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        delay = settings.get("request_delay_seconds", 3)
        max_jobs = settings.get("max_jobs_per_provider", 100)
        company_cap = per_company_cap(max_jobs, len(self.companies))
        jobs: list[RawJobPosting] = []

        for company in self.companies:
            company_count = 0
            token = company["greenhouse_token"]
            display_name = company.get("name", token)
            url = API_URL.format(token=token)
            try:
                resp = httpx.get(url, timeout=20, headers={"User-Agent": "us-job-agent/0.1 (personal job search tool)"})
            except httpx.HTTPError as exc:
                log_action(provider=self.name, company=display_name, action="fetch_board",
                           result="ERROR", error=str(exc))
                time.sleep(delay)
                continue

            if resp.status_code == 404:
                logger.warning("Greenhouse token %r for %r not found (404) - verify it.", token, display_name)
                log_action(provider=self.name, company=display_name, action="fetch_board",
                           result="NOT_FOUND", error=f"token {token} returned 404")
                time.sleep(delay)
                continue
            if resp.status_code != 200:
                log_action(provider=self.name, company=display_name, action="fetch_board",
                           result="HTTP_ERROR", error=f"status {resp.status_code}")
                time.sleep(delay)
                continue

            data = resp.json()
            for posting in data.get("jobs", []):
                title = posting.get("title", "")
                if not title_matches_roles(title, role_keywords):
                    continue

                location = (posting.get("location") or {}).get("name")
                content = html_to_text(posting.get("content", ""))
                job_url = posting.get("absolute_url", "")

                jobs.append(RawJobPosting(
                    source=self.name,
                    source_job_id=str(posting.get("id", "")),
                    company=display_name,
                    title=title,
                    location=location,
                    description=content,
                    url=job_url,
                    canonical_application_url=job_url,
                    date_posted=posting.get("updated_at"),
                ))
                company_count += 1
                if company_count >= company_cap or len(jobs) >= max_jobs:
                    break

            log_action(provider=self.name, company=display_name, action="fetch_board",
                       result="OK", matched=len([j for j in jobs if j.company == display_name]))
            time.sleep(delay)
            if len(jobs) >= max_jobs:
                break

        return ProviderResult(provider=self.name, status=self.status, jobs=jobs)
