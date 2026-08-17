"""Generic company careers-page provider.

Every self-hosted careers page has a different layout, so this cannot work
"out of the box" the way the ATS API providers do. It only scrapes a page
if the user has supplied CSS selectors for it in config/companies.json
(company_careers list: careers_url, job_list_selector, title_selector,
link_selector, location_selector). Companies without selectors configured
are skipped and reported as LIMITED_SUPPORT rather than silently ignored.
"""
from __future__ import annotations

import time
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.providers.base import (
    BaseProvider,
    ProviderResult,
    ProviderStatus,
    RawJobPosting,
    title_matches_roles,
)
from app.utils.logger import get_logger, log_action

logger = get_logger(__name__)


class CompanyCareersProvider(BaseProvider):
    name = "company_careers"
    status = ProviderStatus.LIMITED_SUPPORT

    def __init__(self, companies: list[dict]):
        self.companies = [
            c for c in companies
            if c.get("careers_url") and c.get("job_list_selector") and c.get("title_selector")
        ]
        self.skipped = [
            c.get("name", "?") for c in companies
            if c.get("careers_url") and not (c.get("job_list_selector") and c.get("title_selector"))
        ]

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        delay = settings.get("request_delay_seconds", 3)
        max_jobs = settings.get("max_jobs_per_provider", 100)
        jobs: list[RawJobPosting] = []
        headers = {"User-Agent": "us-job-agent/0.1 (personal job search tool)"}

        for company in self.companies:
            display_name = company.get("name", company["careers_url"])
            try:
                resp = httpx.get(company["careers_url"], timeout=20, headers=headers, follow_redirects=True)
            except httpx.HTTPError as exc:
                log_action(provider=self.name, company=display_name, action="scrape_careers_page",
                           result="ERROR", error=str(exc))
                time.sleep(delay)
                continue

            if resp.status_code != 200:
                log_action(provider=self.name, company=display_name, action="scrape_careers_page",
                           result="HTTP_ERROR", error=f"status {resp.status_code}")
                time.sleep(delay)
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            rows = soup.select(company["job_list_selector"])
            for row in rows:
                title_el = row.select_one(company["title_selector"])
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                if not title_matches_roles(title, role_keywords):
                    continue

                link_el = row.select_one(company.get("link_selector", "")) if company.get("link_selector") else title_el
                href = link_el.get("href") if link_el and link_el.has_attr("href") else None
                job_url = urljoin(company["careers_url"], href) if href else company["careers_url"]

                location = None
                if company.get("location_selector"):
                    loc_el = row.select_one(company["location_selector"])
                    location = loc_el.get_text(strip=True) if loc_el else None

                jobs.append(RawJobPosting(
                    source=self.name,
                    source_job_id=job_url,
                    company=display_name,
                    title=title,
                    location=location,
                    description="",  # full JD requires visiting job_url; left for a detail-fetch pass
                    url=job_url,
                    canonical_application_url=job_url,
                ))
                if len(jobs) >= max_jobs:
                    break

            log_action(provider=self.name, company=display_name, action="scrape_careers_page", result="OK")
            time.sleep(delay)
            if len(jobs) >= max_jobs:
                break

        message = ""
        if self.skipped:
            message = (
                f"Skipped {len(self.skipped)} companies with no CSS selectors configured: "
                f"{', '.join(self.skipped)}. Add job_list_selector/title_selector in config/companies.json."
            )
        return ProviderResult(provider=self.name, status=self.status, jobs=jobs, message=message)
