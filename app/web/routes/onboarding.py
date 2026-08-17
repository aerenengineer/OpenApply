"""First-run onboarding: upload resume -> review draft -> confirm work
authorization (never guessed) -> set job preferences -> Dashboard.

State between steps is kept in user_data/onboarding_state.json (not a
cookie/session - this is a single-user local app) so a page refresh or a
server restart mid-onboarding doesn't lose the parsed draft.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Form, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.config import load_job_preferences, load_settings, save_job_preferences, save_profile, save_settings
from app.resumes.cv_importer import (
    EmptyExtractionError,
    UnsupportedResumeFormat,
    build_master_resume_draft,
    build_profile_draft,
    extract_text,
)
from app.utils.paths import ONBOARDING_STATE_PATH, ensure_user_data_dirs
from app.utils.uploads import UploadRejected, save_resume_upload
from modules import eu as eu_module
from modules import us as us_module

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


def _load_state() -> dict:
    if ONBOARDING_STATE_PATH.exists():
        return json.loads(ONBOARDING_STATE_PATH.read_text(encoding="utf-8"))
    return {}


def _save_state(state: dict) -> None:
    ensure_user_data_dirs()
    ONBOARDING_STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _templates(request: Request):
    return request.app.state.templates


@router.get("")
async def welcome(request: Request):
    state = _load_state()
    if state.get("profile_draft"):
        return RedirectResponse(url="/onboarding/review", status_code=303)
    return _templates(request).TemplateResponse(
        "onboarding/welcome.html", {"request": request, "error": request.query_params.get("error")}
    )


@router.post("/upload")
async def upload(request: Request, resume: UploadFile):
    content = await resume.read()
    try:
        saved_path = save_resume_upload(resume.filename or "resume", content)
    except UploadRejected as exc:
        return RedirectResponse(url=f"/onboarding?error={exc}", status_code=303)

    try:
        text = extract_text(saved_path)
    except (UnsupportedResumeFormat, EmptyExtractionError) as exc:
        return RedirectResponse(url=f"/onboarding?error={exc}", status_code=303)

    profile_draft = build_profile_draft(text, saved_path.name)
    master_draft = build_master_resume_draft(text, saved_path.name)

    state = _load_state()
    state["source_file"] = saved_path.name
    state["profile_draft"] = profile_draft
    state["master_draft"] = master_draft
    _save_state(state)

    return RedirectResponse(url="/onboarding/review", status_code=303)


@router.get("/skip-upload")
async def skip_upload(request: Request):
    """Start from a blank profile instead of uploading a resume."""
    state = _load_state()
    state["source_file"] = None
    state["profile_draft"] = {
        "first_name": "", "last_name": "", "email": "", "phone": "", "country": "", "city": "",
        "linkedin": "", "github": "", "portfolio": "", "skills": [],
        "_experience_blocks": [], "_education_blocks": [], "_projects_blocks": [],
    }
    state["master_draft"] = {"summary_variants": {}, "education": [], "experience": [], "skills": [], "projects": []}
    _save_state(state)
    return RedirectResponse(url="/onboarding/review", status_code=303)


@router.get("/review")
async def review(request: Request):
    state = _load_state()
    draft = state.get("profile_draft")
    if not draft:
        return RedirectResponse(url="/onboarding", status_code=303)
    return _templates(request).TemplateResponse(
        "onboarding/review.html",
        {"request": request, "draft": draft, "source_file": state.get("source_file")},
    )


@router.post("/review")
async def review_submit(
    request: Request,
    first_name: str = Form(""),
    last_name: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    country: str = Form(""),
    city: str = Form(""),
    linkedin: str = Form(""),
    github: str = Form(""),
    portfolio: str = Form(""),
    headline: str = Form(""),
    skills: str = Form(""),
):
    state = _load_state()
    skills_list = [s.strip() for s in skills.split(",") if s.strip()]
    state["confirmed_profile"] = {
        "first_name": first_name.strip(), "last_name": last_name.strip(),
        "email": email.strip(), "phone": phone.strip(),
        "country": country.strip(), "city": city.strip(),
        "linkedin": linkedin.strip(), "github": github.strip(), "portfolio": portfolio.strip(),
        "headline": headline.strip(), "skills": skills_list,
    }
    _save_state(state)
    return RedirectResponse(url="/onboarding/work-authorization", status_code=303)


@router.get("/work-authorization")
async def work_authorization(request: Request):
    state = _load_state()
    if not state.get("confirmed_profile"):
        return RedirectResponse(url="/onboarding", status_code=303)
    return _templates(request).TemplateResponse(
        "onboarding/work_auth.html",
        {
            "request": request,
            "us_questions": us_module.work_authorization_questions(),
            "eu_questions": eu_module.work_authorization_questions(),
        },
    )


def _parse_tristate(value: str | None) -> bool | None:
    if value == "yes":
        return True
    if value == "no":
        return False
    return None  # "unknown" or missing - never defaulted to a guess


@router.post("/work-authorization")
async def work_authorization_submit(request: Request):
    form = await request.form()
    state = _load_state()
    profile = dict(state.get("confirmed_profile") or {})

    for key in (
        "us_citizen", "authorized_to_work_in_us", "require_sponsorship",
        "eu_citizen", "authorized_to_work_in_eu", "willing_to_relocate",
    ):
        profile[key] = _parse_tristate(form.get(key))

    state["confirmed_profile"] = profile
    _save_state(state)
    return RedirectResponse(url="/onboarding/preferences", status_code=303)


@router.get("/preferences")
async def preferences(request: Request):
    state = _load_state()
    if not state.get("confirmed_profile"):
        return RedirectResponse(url="/onboarding", status_code=303)
    settings = load_settings()
    return _templates(request).TemplateResponse(
        "onboarding/preferences.html", {"request": request, "settings": settings}
    )


@router.post("/preferences")
async def preferences_submit(
    request: Request,
    target_roles: str = Form(""),
    target_regions: list[str] = Form([]),
    preferred_locations: str = Form(""),
    minimum_salary: str = Form(""),
):
    state = _load_state()
    profile = dict(state.get("confirmed_profile") or {})
    draft = state.get("profile_draft") or {}
    master_draft = state.get("master_draft") or {}

    roles = [r.strip() for r in target_roles.split(",") if r.strip()]
    locations = [l.strip() for l in preferred_locations.split(",") if l.strip()]
    try:
        min_salary = float(minimum_salary) if minimum_salary.strip() else None
    except ValueError:
        min_salary = None

    profile["preferred_roles"] = roles
    profile["preferred_locations"] = locations
    profile["minimum_salary"] = min_salary
    # Structured education/experience/projects intentionally start empty -
    # cv_importer never auto-structures raw text into entries (see its
    # docstring). The Profile page's editor is where the user fills these
    # in for real, using the raw extracted blocks below as reference.
    profile.setdefault("education", [])
    profile.setdefault("experience", [])
    profile.setdefault("projects", [])
    profile["_raw_extraction_reference"] = {
        "experience_blocks": draft.get("_experience_blocks", []),
        "education_blocks": draft.get("_education_blocks", []),
        "projects_blocks": draft.get("_projects_blocks", []),
    }

    save_profile(profile)

    settings = load_settings()
    settings["target_roles"] = roles or settings.get("target_roles", [])
    settings["target_regions"] = target_regions or settings.get("target_regions", ["US"])
    save_settings(settings)

    job_prefs = load_job_preferences()
    job_prefs.update({
        "target_roles": roles, "target_regions": target_regions or ["US"],
        "preferred_locations": locations, "minimum_salary": min_salary,
    })
    save_job_preferences(job_prefs)

    # Deliberately NOT writing user_data/resumes/master_resume.json here:
    # resume_builder.load_master_resume() falls back to synthesizing an
    # equivalent structure from profile.json when that file doesn't exist,
    # which stays correct as the user fills in real education/experience on
    # the Profile page later. Writing an empty one now would permanently
    # short-circuit that fallback with empty lists. The Resume page offers
    # an explicit "Save as master resume" action once there's real content.

    if ONBOARDING_STATE_PATH.exists():
        ONBOARDING_STATE_PATH.unlink()

    return RedirectResponse(url="/dashboard?onboarded=1", status_code=303)
