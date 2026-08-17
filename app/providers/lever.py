"""Lever job board provider.

Uses Lever's public job-postings JSON API:
    https://api.lever.co/v0/postings/{token}?mode=json
which is the same public, unauthenticated endpoint Lever's own embeddable
job board widget uses.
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

API_URL = "https://api.lever.co/v0/postings/{token}?mode=json"


class LeverProvider(BaseProvider):
    name = "lever"
    status = ProviderStatus.ACTIVE

    def __init__(self, companies: list[dict]):
        self.companies = [c for c in companies if c.get("lever_token")]

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        delay = settings.get("request_delay_seconds", 3)
        max_jobs = settings.get("max_jobs_per_provider", 100)
        company_cap = per_company_cap(max_jobs, len(self.companies))
        jobs: list[RawJobPosting] = []

        for company in self.companies:
            company_count = 0
            token = company["lever_token"]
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
                logger.warning("Lever token %r for %r not found (404) - verify it.", token, display_name)
                log_action(provider=self.name, company=display_name, action="fetch_board",
                           result="NOT_FOUND", error=f"token {token} returned 404")
                time.sleep(delay)
                continue
            if resp.status_code != 200:
                log_action(provider=self.name, company=display_name, action="fetch_board",
                           result="HTTP_ERROR", error=f"status {resp.status_code}")
                time.sleep(delay)
                continue

            for posting in resp.json():
                title = posting.get("text", "")
                if not title_matches_roles(title, role_keywords):
                    continue

                categories = posting.get("categories", {}) or {}
                location = categories.get("location")
                description_html = posting.get("descriptionPlain") or posting.get("description", "")
                lists = posting.get("lists", []) or []
                requirements = "\n".join(
                    html_to_text(item.get("content", "")) for item in lists
                    if "requirement" in (item.get("text") or "").lower()
                    or "qualif" in (item.get("text") or "").lower()
                )
                job_url = posting.get("hostedUrl", "")

                jobs.append(RawJobPosting(
                    source=self.name,
                    source_job_id=str(posting.get("id", "")),
                    company=display_name,
                    title=title,
                    location=location,
                    description=html_to_text(description_html),
                    requirements=requirements or None,
                    url=job_url,
                    canonical_application_url=posting.get("applyUrl") or job_url,
                    date_posted=str(posting.get("createdAt", "")) or None,
                    remote_status=categories.get("commitment"),
                ))
                company_count += 1
                if company_count >= company_cap or len(jobs) >= max_jobs:
                    break

            log_action(provider=self.name, company=display_name, action="fetch_board", result="OK")
            time.sleep(delay)
            if len(jobs) >= max_jobs:
                break

        return ProviderResult(provider=self.name, status=self.status, jobs=jobs)
