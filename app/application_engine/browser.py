"""Playwright browser management.

Launches a *persistent* Chromium context stored under ./browser_profile/,
so that if the user logs into LinkedIn/Indeed/a company's SSO once by hand,
that real session is reused on later runs instead of the agent trying to
authenticate itself. No fingerprint spoofing, no stealth plugins, no proxy
rotation - this is a plain Playwright Chromium context.

Headless is controlled by config/settings.json's browser_headless
(defaults to False so the user can see - and stop - anything happening in
the browser, which matters for a tool that fills out real forms).
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from app.utils.paths import BROWSER_PROFILE_DIR as PROFILE_DIR

# Title markers for full-page interstitial challenges (Cloudflare, etc).
CAPTCHA_TITLE_MARKERS = [
    "just a moment", "attention required", "please wait", "checking your browser",
]

# Specific challenge phrases - NOT a bare "captcha" substring. Most ATS
# application forms (Greenhouse in particular) embed an invisible reCAPTCHA
# v3 badge/script on every normal, non-challenging page load; that markup
# contains the word "recaptcha" (which contains "captcha") even when no
# challenge is being shown. Matching on page.content() (raw HTML, including
# hidden elements/scripts) against a bare "captcha" substring produced
# false positives on ordinary application forms - this list is deliberately
# specific full phrases only, checked against rendered VISIBLE text.
CAPTCHA_TEXT_PHRASES = [
    "verify you are human",
    "i'm not a robot",
    "please verify you're not a robot",
    "please verify you are not a robot",
    "let's do a quick security check",
    "unusual traffic from your computer network",
    "checking your browser before accessing",
    "please stand by, while we are checking your browser",
    "additional verification required",
    "confirm you are human",
    "enable javascript and cookies to continue",
]

# A genuinely PRESENTED challenge renders a visible iframe. An invisible
# reCAPTCHA v3 badge (present on most Greenhouse forms by default) does not
# match these selectors and must not trigger a false positive.
CAPTCHA_CHALLENGE_IFRAME_SELECTOR = (
    'iframe[src*="recaptcha/api2/bframe"], '
    'iframe[title*="recaptcha challenge"], '
    'iframe[src*="hcaptcha.com"][src*="challenge"]'
)


class CaptchaDetected(Exception):
    """Raised when a CAPTCHA / bot-check page is detected. Callers must stop
    and surface USER ACTION REQUIRED - never attempt to solve or bypass it."""


@contextmanager
def launch_browser(settings: dict) -> Iterator["playwright.sync_api.BrowserContext"]:  # noqa: F821
    from playwright.sync_api import sync_playwright

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    headless = settings.get("browser_headless", False)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=headless,
            viewport={"width": 1400, "height": 1000},
        )
        try:
            yield context
        finally:
            context.close()


def page_looks_like_captcha(page) -> bool:
    try:
        title = (page.title() or "").lower()
    except Exception:
        title = ""
    if any(marker in title for marker in CAPTCHA_TITLE_MARKERS):
        return True

    try:
        challenge_iframe = page.locator(CAPTCHA_CHALLENGE_IFRAME_SELECTOR)
        if challenge_iframe.count() > 0 and challenge_iframe.first.is_visible():
            return True
    except Exception:
        pass

    try:
        # Rendered visible text only (not raw HTML) - an invisible badge's
        # markup/script never shows up here, only text actually on screen.
        body_text = page.locator("body").inner_text(timeout=2000).lower()
    except Exception:
        body_text = ""
    return any(phrase in body_text for phrase in CAPTCHA_TEXT_PHRASES)


def guard_against_captcha(page) -> None:
    if page_looks_like_captcha(page):
        raise CaptchaDetected(
            "A CAPTCHA / bot-verification page was detected. Stopping automatically - "
            "please resolve it manually in the open browser window (USER ACTION REQUIRED)."
        )
