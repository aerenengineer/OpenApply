"""Application modes, auto-submit gating, and the ASSISTED-mode form-filling
orchestrator that ties browser + form_detector + field_mapper + screening +
uploader together.

Modes (spec section 20):
    DISCOVERY    - find & analyze jobs only, no browser form interaction.
    ASSISTED     - fills the form, stops before Submit, for user review.
    AUTO_ALLOWED - may submit, but ONLY for providers the user explicitly
                   allow-listed in config/settings.json
                   (auto_submit_allowed_providers).

LinkedIn and Indeed can never auto-submit, in any mode - hard-coded here,
not just documented.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field as dc_field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.application_engine.browser import CaptchaDetected, guard_against_captcha, launch_browser
from app.application_engine.field_mapper import map_field, risk_tier as field_risk_tier
from app.application_engine.form_detector import DetectedField, detect_fields
from app.application_engine.screening import (
    UNKNOWN_QUESTION,
    load_canonical_questions,
    match_question,
    resolve_answer,
)
from app.application_engine.uploader import upload_file
from app.utils.logger import get_logger, log_action
from app.utils.paths import SCREENSHOTS_ERROR_DIR

logger = get_logger(__name__)


def _slugify(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", (value or "unknown").strip().lower()).strip("-") or "unknown"


def _save_error_screenshot(page, company: str, title: str) -> Optional[Path]:
    """Best-effort error screenshot for debugging - never raises. Only the
    rendered page is captured (no separate dump of form field values, which
    could contain personal data), and the filename itself carries no PII."""
    if page is None:
        return None
    try:
        SCREENSHOTS_ERROR_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = SCREENSHOTS_ERROR_DIR / f"{timestamp}_{_slugify(company)}_{_slugify(title)}.png"
        page.screenshot(path=str(path), full_page=True)
        return path
    except Exception as exc:
        logger.warning("Could not save error screenshot: %s", exc)
        return None


class ApplicationMode:
    DISCOVERY = "DISCOVERY"
    ASSISTED = "ASSISTED"
    AUTO_ALLOWED = "AUTO_ALLOWED"


NEVER_AUTO_SUBMIT_PROVIDERS = {"linkedin", "indeed"}

FIELD_TO_PROFILE_BOOL = {
    "us_citizen": "us_citizen",
    "work_authorization": "authorized_to_work_in_us",
    "sponsorship": "require_sponsorship",
    "relocation": "willing_to_relocate",
}

YES_WORDS = {"yes", "true", "y", "i do"}
NO_WORDS = {"no", "false", "n", "i do not", "i don't"}


def can_auto_submit(mode: str, provider: str, settings: dict) -> bool:
    provider = (provider or "").lower()
    if provider in NEVER_AUTO_SUBMIT_PROVIDERS:
        return False
    if provider in (settings.get("auto_submit_never") or []):
        return False
    if mode != ApplicationMode.AUTO_ALLOWED:
        return False
    return provider in (settings.get("auto_submit_allowed_providers") or [])


@dataclass
class FilledField:
    label: str
    canonical_key: Optional[str]
    risk_tier: str
    resolution: str
    value: Any
    filled: bool
    element_type: str = ""


@dataclass
class ApplicationReview:
    job_id: int
    company: str
    title: str
    location: str
    application_url: str
    match_score: Optional[int]
    sponsorship_status: str
    sponsorship_confidence: int
    resume_path: Optional[str]
    cover_letter_text: Optional[str]
    filled_fields: list[FilledField] = dc_field(default_factory=list)
    unknown_questions: list[str] = dc_field(default_factory=list)
    status: str = "READY_FOR_USER_REVIEW"  # or USER_ACTION_REQUIRED / ERROR
    message: str = ""


def _find_boolean_option(options: list[str], value: bool) -> Optional[str]:
    target = YES_WORDS if value else NO_WORDS
    for opt in options:
        if opt.strip().lower() in target:
            return opt
    for opt in options:
        ol = opt.strip().lower()
        if value and re.search(r"\byes\b", ol) and not re.search(r"\bno\b", ol):
            return opt
        if not value and (re.search(r"\bno\b", ol) or "not" in ol or "won't" in ol):
            return opt
    return None


def _low_risk_value(canonical_key: str, profile: dict) -> Optional[str]:
    mapping = {
        "first_name": profile.get("first_name"),
        "last_name": profile.get("last_name"),
        "full_name": f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip(),
        "email": profile.get("email"),
        "phone": profile.get("phone"),
        "location": ", ".join(filter(None, [profile.get("city"), profile.get("country")])),
        "country": profile.get("country"),
        "linkedin": profile.get("linkedin"),
        "github": profile.get("github"),
        "portfolio": profile.get("portfolio"),
    }
    return mapping.get(canonical_key) or None


def _fill_detected_field(det: DetectedField, value: Any, resume_path: Optional[Path] = None) -> bool:
    try:
        if det.element_type == "file":
            if resume_path:
                upload_file(det.locator, resume_path)
                return True
            return False

        if det.element_type == "select":
            opt = _find_boolean_option(det.options, bool(value)) if isinstance(value, bool) else value
            if opt and opt in det.options:
                det.locator.select_option(label=opt)
                return True
            return False

        if det.element_type == "radio":
            opt = _find_boolean_option(det.options, bool(value)) if isinstance(value, bool) else value
            if opt and opt in det.option_locators:
                det.option_locators[opt].check()
                return True
            return False

        if det.element_type == "checkbox":
            if bool(value):
                det.locator.check()
            else:
                det.locator.uncheck()
            return True

        # text / email / tel / textarea / everything else
        det.locator.fill(str(value))
        return True
    except Exception as exc:
        logger.warning("Failed to fill field %r: %s", det.label, exc)
        return False


def run_assisted_application(
    job: dict,
    profile: dict,
    answers: dict,
    settings: dict,
    resume_path: Optional[Path] = None,
    cover_letter_text: Optional[str] = None,
) -> ApplicationReview:
    """Open the job's canonical application page, detect the form, fill
    LOW_RISK + LOCKED_FACT fields, and stop before Submit. Returns an
    ApplicationReview describing exactly what was (and wasn't) filled, for
    the user to inspect before ever clicking Submit themselves.
    """
    application_url = job.get("canonical_application_url") or job.get("url")
    provider = (job.get("source") or "").lower()

    review = ApplicationReview(
        job_id=job.get("id"),
        company=job.get("company", ""),
        title=job.get("title", ""),
        location=job.get("location", ""),
        application_url=application_url or "",
        match_score=job.get("match_score"),
        sponsorship_status=job.get("sponsorship_status", "UNKNOWN"),
        sponsorship_confidence=job.get("sponsorship_confidence", 0),
        resume_path=str(resume_path) if resume_path else None,
        cover_letter_text=cover_letter_text,
    )

    if provider in NEVER_AUTO_SUBMIT_PROVIDERS or not application_url:
        review.status = "USER_ACTION_REQUIRED"
        review.message = (
            f"'{provider or 'unknown'}' postings are discovery-only and have no canonical "
            "employer application URL on file. Find the employer's own careers page and apply there."
        )
        log_action(provider=provider, company=review.company, job_title=review.title,
                   action="assisted_application", result="USER_ACTION_REQUIRED", error=review.message)
        return review

    canonical_questions = load_canonical_questions()

    try:
        with launch_browser(settings) as context:
            page = context.new_page()
            try:
                _run_form_fill(
                    page, application_url, profile, answers, canonical_questions,
                    resume_path, cover_letter_text, review,
                )
            except CaptchaDetected as exc:
                # Screenshot while the page/context is still alive - taking it
                # from outside this `with` block is too late, the browser is
                # already torn down by then.
                review.status = "USER_ACTION_REQUIRED"
                review.message = str(exc)
                _save_error_screenshot(page, review.company, review.title)
                log_action(provider=provider, company=review.company, job_title=review.title,
                           action="assisted_application", result="USER_ACTION_REQUIRED", error=str(exc))
            except Exception as exc:
                review.status = "ERROR"
                review.message = f"Application form automation failed: {exc}"
                _save_error_screenshot(page, review.company, review.title)
                log_action(provider=provider, company=review.company, job_title=review.title,
                           action="assisted_application", result="ERROR", error=str(exc))
    except Exception as exc:
        # launch_browser/context creation itself failed (e.g. Chromium not
        # installed) - there was never a live page to screenshot.
        review.status = "ERROR"
        review.message = f"Could not launch browser: {exc}"
        log_action(provider=provider, company=review.company, job_title=review.title,
                   action="assisted_application", result="ERROR", error=str(exc))
        return review

    log_action(provider=provider, company=review.company, job_title=review.title,
               action="assisted_application", result=review.status,
               unknown_questions=len(review.unknown_questions))
    return review


def _run_form_fill(
    page, application_url: str, profile: dict, answers: dict, canonical_questions: dict,
    resume_path: Optional[Path], cover_letter_text: Optional[str], review: ApplicationReview,
) -> None:
    """The actual per-page navigate/detect/fill work, factored out so the
    CAPTCHA/error handling in run_assisted_application can screenshot the
    still-open page before the browser context closes."""
    page.goto(application_url, wait_until="domcontentloaded", timeout=30000)
    guard_against_captcha(page)

    detected = detect_fields(page)
    for det in detected:
        canonical_key = map_field(det.label)
        resolution = "UNKNOWN_QUESTION"
        value: Any = None
        tier = "UNKNOWN"

        if canonical_key:
            tier = field_risk_tier(canonical_key)

            if tier == "LOW_RISK":
                if canonical_key == "resume":
                    value = str(resume_path) if resume_path else None
                    resolution = "LOCKED_FROM_PROFILE" if value else "USER_ACTION_REQUIRED"
                else:
                    value = _low_risk_value(canonical_key, profile)
                    resolution = "LOCKED_FROM_PROFILE" if value else "USER_ACTION_REQUIRED"

            elif tier == "LOCKED_FACT":
                profile_field = FIELD_TO_PROFILE_BOOL.get(canonical_key)
                if profile_field and profile_field in profile:
                    value = profile[profile_field]
                    resolution = "LOCKED_FROM_PROFILE"
                else:
                    resolution = "UNKNOWN_QUESTION"

            elif tier == "DEMOGRAPHIC":
                eeo = (answers or {}).get("eeo", {}) or {}
                value = eeo.get(canonical_key)
                resolution = "LOCKED_FROM_ANSWERS" if value is not None else "USER_ACTION_REQUIRED"

            elif tier == "CONTEXTUAL":
                value = cover_letter_text
                resolution = "CONTEXTUAL" if value else "USER_ACTION_REQUIRED"

        else:
            # Not a field_mapper pattern - try the broader canonical
            # question list (salary, why-this-company, etc).
            matched_key, info = match_question(det.label, canonical_questions)
            if matched_key:
                canonical_key = matched_key
                resolution, value = resolve_answer(matched_key, info, profile, answers)
                tier = "LOCKED_FACT" if info.get("locked") else (
                    "CONTEXTUAL" if info.get("contextual") else "UNKNOWN"
                )
                if resolution == "CONTEXTUAL":
                    value = cover_letter_text

        filled = False
        if value is not None and resolution in ("LOCKED_FROM_PROFILE", "LOCKED_FROM_ANSWERS", "CONTEXTUAL"):
            filled = _fill_detected_field(det, value, resume_path=resume_path)

        review.filled_fields.append(FilledField(
            label=det.label or "(no label detected)",
            canonical_key=canonical_key,
            risk_tier=tier,
            resolution=resolution,
            value=value,
            filled=filled,
            element_type=det.element_type,
        ))

        if resolution in ("UNKNOWN_QUESTION", "USER_ACTION_REQUIRED") and det.label:
            review.unknown_questions.append(det.label)

    review.status = "READY_FOR_USER_REVIEW"
    if review.unknown_questions:
        review.message = (
            f"{len(review.unknown_questions)} field(s) could not be confidently answered - "
            "resolve them manually in the browser before submitting."
        )
