"""Regression tests for CAPTCHA detection false positives.

Real bug found during live end-to-end testing: Greenhouse (and many other
ATS forms) embed an invisible reCAPTCHA v3 badge/script on every ordinary,
non-challenging application page. Matching a bare "captcha" substring
against raw page HTML (which includes hidden markup/scripts) flagged
completely normal application forms as CAPTCHA challenges, silently
blocking the entire ASSISTED apply flow on a large fraction of real postings.
"""
import pytest

playwright_sync_api = pytest.importorskip("playwright.sync_api")

from app.application_engine.browser import page_looks_like_captcha  # noqa: E402

NORMAL_FORM_HTML = """
<!DOCTYPE html>
<html><head><title>Apply for Electrical Engineer</title></head>
<body>
  <h1>Apply for this job</h1>
  <input type="text" placeholder="First Name" />
  <input type="text" placeholder="Last Name" />
  <!-- Invisible reCAPTCHA v3 badge, present on virtually every Greenhouse form -->
  <div class="grecaptcha-badge" style="visibility: hidden;">protected by reCAPTCHA</div>
  <script>var recaptchaSiteKey = "abc123";</script>
  <button>Submit application</button>
</body></html>
"""

ACTIVE_CHALLENGE_HTML = """
<!DOCTYPE html>
<html><head><title>Just a moment...</title></head>
<body>
  <p>Checking your browser before accessing this site.</p>
</body></html>
"""

ACTIVE_TEXT_CHALLENGE_HTML = """
<!DOCTYPE html>
<html><head><title>Security check</title></head>
<body>
  <p>Please verify you are not a robot to continue.</p>
</body></html>
"""


@pytest.fixture(scope="module")
def browser_page():
    with playwright_sync_api.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        yield page
        browser.close()


def test_invisible_recaptcha_badge_is_not_flagged(browser_page, tmp_path):
    """The bug: a normal application form with an invisible reCAPTCHA v3
    badge must NOT be treated as a CAPTCHA challenge."""
    html_path = tmp_path / "form.html"
    html_path.write_text(NORMAL_FORM_HTML, encoding="utf-8")
    browser_page.goto(html_path.resolve().as_uri())
    assert page_looks_like_captcha(browser_page) is False


def test_cloudflare_style_interstitial_is_flagged(browser_page, tmp_path):
    html_path = tmp_path / "challenge.html"
    html_path.write_text(ACTIVE_CHALLENGE_HTML, encoding="utf-8")
    browser_page.goto(html_path.resolve().as_uri())
    assert page_looks_like_captcha(browser_page) is True


def test_explicit_challenge_text_is_flagged(browser_page, tmp_path):
    html_path = tmp_path / "challenge2.html"
    html_path.write_text(ACTIVE_TEXT_CHALLENGE_HTML, encoding="utf-8")
    browser_page.goto(html_path.resolve().as_uri())
    assert page_looks_like_captcha(browser_page) is True
