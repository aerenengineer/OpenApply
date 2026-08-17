"""SmartRecruiters job board provider.

Uses SmartRecruiters' public postings API:
    https://api.smartrecruiters.com/v1/companies/{token}/postings
which is the public, unauthenticated endpoint behind
careers.smartrecruiters.com/{token}.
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

LIST_URL = "https://api.smartrecruiters.com/v1/companies/{token}/postings"
DETAIL_URL = "https://api.smartrecruiters.com/v1/companies/{token}/postings/{posting_id}"


class SmartRecruitersProvider(BaseProvider):
    name = "smartrecruiters"
    status = ProviderStatus.ACTIVE

    def __init__(self, companies: list[dict]):
        self.companies = [c for c in companies if c.get("smartrecruiters_token")]

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        delay = settings.get("request_delay_seconds", 3)
        max_jobs = settings.get("max_jobs_per_provider", 100)
        company_cap = per_company_cap(max_jobs, len(self.companies))
        jobs: list[RawJobPosting] = []
        headers = {"User-Agent": "us-job-agent/0.1 (personal job search tool)"}

        for company in self.companies:
            company_count = 0
            token = company["smartrecruiters_token"]
            display_name = company.get("name", token)
            url = LIST_URL.format(token=token)
            try:
                resp = httpx.get(url, timeout=20, headers=headers)
            except httpx.HTTPError as exc:
                log_action(provider=self.name, company=display_name, action="fetch_board",
                           result="ERROR", error=str(exc))
                time.sleep(delay)
                continue

            if resp.status_code == 404:
                logger.warning("SmartRecruiters token %r for %r not found (404) - verify it.", token, display_name)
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
            for posting in data.get("content", []):
                title = posting.get("name", "")
                if not title_matches_roles(title, role_keywords):
                    continue

                location_obj = posting.get("location", {}) or {}
                location = ", ".join(
                    filter(None, [location_obj.get("city"), location_obj.get("region")])
                ) or location_obj.get("country")

                job_url = posting.get("ref") or f"https://jobs.smartrecruiters.com/{token}/{posting.get('id')}"

                description = ""
                posting_id = posting.get("id")
                if posting_id:
                    try:
                        detail_resp = httpx.get(
                            DETAIL_URL.format(token=token, posting_id=posting_id),
                            timeout=20, headers=headers,
                        )
                        if detail_resp.status_code == 200:
                            detail = detail_resp.json()
                            sections = (detail.get("jobAd") or {}).get("sections", {}) or {}
                            parts = []
                            for section in sections.values():
                                if isinstance(section, dict) and section.get("text"):
                                    parts.append(html_to_text(section["text"]))
                            description = "\n\n".join(parts)
                        time.sleep(min(delay, 1.5))
                    except httpx.HTTPError:
                        pass

                jobs.append(RawJobPosting(
                    source=self.name,
                    source_job_id=str(posting_id or ""),
                    company=display_name,
                    title=title,
                    location=location or None,
                    description=description,
                    url=job_url,
                    canonical_application_url=job_url,
                    date_posted=posting.get("releasedDate") or posting.get("createdOn"),
                ))
                company_count += 1
                if company_count >= company_cap or len(jobs) >= max_jobs:
                    break

            log_action(provider=self.name, company=display_name, action="fetch_board", result="OK")
            time.sleep(delay)
            if len(jobs) >= max_jobs:
                break

        return ProviderResult(provider=self.name, status=self.status, jobs=jobs)
