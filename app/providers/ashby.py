"""Ashby job board provider.

Uses Ashby's public job-board posting API:
    https://api.ashbyhq.com/posting-api/job-board/{token}
which is the public, unauthenticated endpoint behind jobs.ashbyhq.com/{token}.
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

API_URL = "https://api.ashbyhq.com/posting-api/job-board/{token}"


class AshbyProvider(BaseProvider):
    name = "ashby"
    status = ProviderStatus.ACTIVE

    def __init__(self, companies: list[dict]):
        self.companies = [c for c in companies if c.get("ashby_token")]

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        delay = settings.get("request_delay_seconds", 3)
        max_jobs = settings.get("max_jobs_per_provider", 100)
        company_cap = per_company_cap(max_jobs, len(self.companies))
        jobs: list[RawJobPosting] = []

        for company in self.companies:
            company_count = 0
            token = company["ashby_token"]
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
                logger.warning("Ashby token %r for %r not found (404) - verify it.", token, display_name)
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

                job_url = posting.get("jobUrl") or posting.get("applyUrl", "")
                description_html = posting.get("descriptionHtml") or posting.get("descriptionPlain", "")

                jobs.append(RawJobPosting(
                    source=self.name,
                    source_job_id=str(posting.get("id", "")),
                    company=display_name,
                    title=title,
                    location=posting.get("location"),
                    description=html_to_text(description_html),
                    url=job_url,
                    canonical_application_url=posting.get("applyUrl") or job_url,
                    date_posted=posting.get("publishedAt"),
                    remote_status="Remote" if posting.get("isRemote") else None,
                ))
                company_count += 1
                if company_count >= company_cap or len(jobs) >= max_jobs:
                    break

            log_action(provider=self.name, company=display_name, action="fetch_board", result="OK")
            time.sleep(delay)
            if len(jobs) >= max_jobs:
                break

        return ProviderResult(provider=self.name, status=self.status, jobs=jobs)
