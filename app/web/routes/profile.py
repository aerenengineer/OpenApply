from __future__ import annotations

import json

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.config import load_profile, save_profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("")
async def profile_page(request: Request):
    profile = load_profile(required=False) or {}
    return request.app.state.templates.TemplateResponse(
        "profile.html",
        {
            "request": request, "profile": profile,
            "structured_json": json.dumps(
                {k: profile.get(k, []) for k in ("education", "experience", "projects")},
                indent=2, ensure_ascii=False,
            ),
            "error": request.query_params.get("error"),
        },
    )


@router.post("")
async def profile_save(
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
    structured_json: str = Form("{}"),
):
    profile = load_profile(required=False) or {}
    try:
        structured = json.loads(structured_json)
    except json.JSONDecodeError as exc:
        return RedirectResponse(url=f"/profile?error=Invalid JSON in structured data: {exc}", status_code=303)

    profile.update({
        "first_name": first_name.strip(), "last_name": last_name.strip(),
        "email": email.strip(), "phone": phone.strip(),
        "country": country.strip(), "city": city.strip(),
        "linkedin": linkedin.strip(), "github": github.strip(), "portfolio": portfolio.strip(),
        "headline": headline.strip(),
        "skills": [s.strip() for s in skills.split(",") if s.strip()],
    })
    for key in ("education", "experience", "projects"):
        if key in structured:
            profile[key] = structured[key]

    save_profile(profile)
    return RedirectResponse(url="/profile", status_code=303)
