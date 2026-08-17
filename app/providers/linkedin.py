"""LinkedIn provider - discovery only, LIMITED_SUPPORT.

Hard rules enforced throughout this project (see application_state.py):
  - LinkedIn is discovery-only. This provider never clicks Apply/Submit.
  - Auto-submit for LinkedIn is hard-coded OFF, in every application mode.
  - No CAPTCHA/bot-check bypass: if LinkedIn shows a verification
    challenge, we stop immediately and report USER_ACTION_REQUIRED.
  - No aggressive polling: one page of results per query, real delays.

Uses the persistent browser profile (app.application_engine.browser) so
that if the user is already logged into LinkedIn in that Chromium profile,
public job search results render normally. Logged-out browsing also works
for LinkedIn's public job search but tends to hit login walls faster.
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

SEARCH_URL = "https://www.linkedin.com/jobs/search/?keywords={query}&location=United%20States"


class LinkedInProvider(BaseProvider):
    name = "linkedin"
    status = ProviderStatus.LIMITED_SUPPORT

    def search(self, role_keywords: list[str], settings: dict) -> ProviderResult:
        max_jobs = settings.get("max_jobs_per_provider", 100)
        delay = settings.get("request_delay_seconds", 3)
        queries = role_keywords[:5]  # keep discovery light - LinkedIn rate-limits aggressively
        jobs: list[RawJobPosting] = []

        try:
            with launch_browser(settings) as context:
                page = context.new_page()
                for query in queries:
                    url = SEARCH_URL.format(query=urllib.parse.quote(f"{query} visa sponsorship"))
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(delay)
                    guard_against_captcha(page)

                    cards = page.locator("div.base-card").all()
                    for card in cards:
                        if len(jobs) >= max_jobs:
                            break
                        try:
                            title = collapse_whitespace(card.locator("h3").first.inner_text(timeout=2000))
                            company = collapse_whitespace(card.locator("h4").first.inner_text(timeout=2000))
                            location = collapse_whitespace(card.locator("span.job-search-card__location").first.inner_text(timeout=2000))
                            job_url = card.locator("a.base-card__full-link").first.get_attribute("href") or ""
                            job_url = job_url.split("?")[0]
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
                            description="",  # discovery only; description requires opening the listing
                            url=job_url,
                            canonical_application_url=None,  # never treat LinkedIn URL as canonical apply target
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
        except Exception as exc:  # Playwright/browser errors, missing chromium install, etc.
            logger.warning("LinkedIn discovery failed: %s", exc)
            log_action(provider=self.name, action="search", result="ERROR", error=str(exc))
            return ProviderResult(
                provider=self.name, status=ProviderStatus.LIMITED_SUPPORT, jobs=jobs,
                message=f"LinkedIn discovery could not complete: {exc}",
            )

        return ProviderResult(
            provider=self.name, status=self.status, jobs=jobs,
            message="LinkedIn is discovery-only. Canonical application URLs are left unset - "
                    "find the employer's own careers page before applying, do not submit through LinkedIn.",
        )
