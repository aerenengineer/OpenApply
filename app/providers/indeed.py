"""Indeed provider - discovery only, LIMITED_SUPPORT.

Same rules as linkedin.py: discovery only, never auto-submits, stops on
any CAPTCHA/bot-check, light request volume with real delays.
"""
from __future__ import annotations

import time
import urllib.parse

from app.application_engine.browser import (
    CaptchaDetected,
    guard_against_captcha,
    launch_browser,
)
from app.providers.base import BaseProvider, ProviderResult, ProviderStatus, RawJobPosting
from app.utils.logger import get_logger, log_action
from app.utils.normalize import collapse_whitespace

logger = get_logger(__name__)

SEARCH_URL = "https://www.indeed.com/jobs?q={query}&l=United+States"


class IndeedProvider(BaseProvider):
    name = "indeed"
    status = ProviderStatus.LIMITED_SUPPORT

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        max_jobs = settings.get("max_jobs_per_provider", 100)
        delay = settings.get("request_delay_seconds", 3)
        queries = role_keywords[:5]
        jobs: list[RawJobPosting] = []

        try:
            with launch_browser(settings) as context:
                page = context.new_page()
                for query in queries:
                    url = SEARCH_URL.format(query=urllib.parse.quote(f"{query} visa sponsorship"))
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(delay)
                    guard_against_captcha(page)

                    cards = page.locator("div.job_seen_beacon").all()
                    for card in cards:
                        if len(jobs) >= max_jobs:
                            break
                        try:
                            title = collapse_whitespace(card.locator("h2.jobTitle").first.inner_text(timeout=2000))
                            company = collapse_whitespace(card.locator("span.companyName").first.inner_text(timeout=2000))
                            location = collapse_whitespace(card.locator("div.companyLocation").first.inner_text(timeout=2000))
                            href = card.locator("h2.jobTitle a").first.get_attribute("href") or ""
                            job_url = urllib.parse.urljoin("https://www.indeed.com", href)
                        except Exception:
                            continue
                        if not title or not company or not job_url:
                            continue
                        jobs.append(RawJobPosting(
                            source=self.name,
                            source_job_id=job_url,
                            company=company,
                            title=title,
                            location=location or None,
                            description="",
                            url=job_url,
                            canonical_application_url=None,
                        ))
                    log_action(provider=self.name, action="search", result="OK", query=query, found=len(cards))
                    time.sleep(delay)
                    if len(jobs) >= max_jobs:
                        break
        except CaptchaDetected as exc:
            log_action(provider=self.name, action="search", result="USER_ACTION_REQUIRED", error=str(exc))
            return ProviderResult(
                provider=self.name, status=ProviderStatus.USER_ACTION_REQUIRED,
                jobs=jobs, message=str(exc),
            )
        except Exception as exc:
            logger.warning("Indeed discovery failed: %s", exc)
            log_action(provider=self.name, action="search", result="ERROR", error=str(exc))
            return ProviderResult(
                provider=self.name, status=ProviderStatus.LIMITED_SUPPORT, jobs=jobs,
                message=f"Indeed discovery could not complete: {exc}",
            )

        return ProviderResult(
            provider=self.name, status=self.status, jobs=jobs,
            message="Indeed is discovery-only. Canonical application URLs are left unset - "
                    "find the employer's own careers page before applying, do not submit through Indeed.",
        )
