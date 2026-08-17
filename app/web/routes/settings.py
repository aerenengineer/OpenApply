from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.ai import AVAILABLE_PROVIDERS
from app.config import load_settings, save_settings
from app.providers import PROVIDER_CLASSES

router = APIRouter(prefix="/settings", tags=["settings"])

ALL_PROVIDERS = list(PROVIDER_CLASSES.keys())


@router.get("")
async def settings_page(request: Request):
    settings = load_settings()
    return request.app.state.templates.TemplateResponse(
        "settings.html",
        {
            "request": request, "settings": settings, "all_providers": ALL_PROVIDERS,
            "ai_providers": AVAILABLE_PROVIDERS,
        },
    )


@router.post("")
async def settings_save(
    browser_headless: str = Form("false"),
    default_mode: str = Form("ASSISTED"),
    minimum_match_score: int = Form(40),
    max_jobs_per_provider: int = Form(200),
    request_delay_seconds: int = Form(3),
    enabled_providers: list[str] = Form([]),
    auto_submit_allowed_providers: list[str] = Form([]),
    target_regions: list[str] = Form([]),
    ai_provider: str = Form("none"),
    ai_model: str = Form(""),
):
    settings = load_settings()
    settings.update({
        "browser_headless": browser_headless == "true",
        "default_mode": default_mode,
        "minimum_match_score": minimum_match_score,
        "max_jobs_per_provider": max_jobs_per_provider,
        "request_delay_seconds": request_delay_seconds,
        "enabled_providers": enabled_providers,
        "auto_submit_allowed_providers": auto_submit_allowed_providers,
        "target_regions": target_regions or ["US"],
        "ai_provider": ai_provider,
        "ai_model": ai_model,
    })
    save_settings(settings)
    return RedirectResponse(url="/settings", status_code=303)
