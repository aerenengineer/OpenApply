"""FastAPI application factory for the OpenApply web UI."""
from __future__ import annotations

from pathlib import Path

import jinja2
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import is_onboarded
from app.utils.paths import ensure_user_data_dirs

WEB_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"

VERSION = "0.1.0"

# Paths that must always be reachable even before onboarding is complete -
# the onboarding flow itself, static assets, and the About/Logs pages
# (useful for debugging a broken onboarding attempt).
ONBOARDING_EXEMPT_PREFIXES = ("/onboarding", "/static", "/about", "/logs", "/health")


class SimpleTemplates:
    """Minimal drop-in for fastapi.templating.Jinja2Templates.

    fastapi/starlette's own Jinja2Templates wrapper hits a Jinja2 template
    cache-key bug on some dependency version combinations (a bare
    Jinja2Templates().TemplateResponse() call raises "cannot use 'tuple' as
    a dict key" from inside jinja2's internal LRU cache). This bypasses that
    wrapper entirely and drives jinja2.Environment directly - same
    templating engine, same .html files, none of the wrapper's caching bug.
    """

    def __init__(self, directory: Path):
        self.env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(directory)),
            autoescape=jinja2.select_autoescape(["html"]),
        )

    def TemplateResponse(self, name: str, context: dict, status_code: int = 200) -> HTMLResponse:
        template = self.env.get_template(name)
        html = template.render(**context)
        return HTMLResponse(html, status_code=status_code)


templates = SimpleTemplates(TEMPLATES_DIR)
templates.env.globals["APP_VERSION"] = VERSION


def create_app() -> FastAPI:
    ensure_user_data_dirs()

    app = FastAPI(title="OpenApply", version=VERSION)
    app.state.templates = templates

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def onboarding_gate(request: Request, call_next):
        path = request.url.path
        if not is_onboarded() and not any(path.startswith(p) for p in ONBOARDING_EXEMPT_PREFIXES):
            if path == "/":
                return RedirectResponse(url="/onboarding", status_code=303)
            if request.method == "GET" and not path.startswith("/api"):
                return RedirectResponse(url="/onboarding", status_code=303)
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "status_code": exc.status_code, "detail": exc.detail},
            status_code=exc.status_code,
        )

    from app.web.routes import (
        about, answers, applications, dashboard, discover, jobs,
        logs, onboarding, profile, resume, settings as settings_route, sponsorship,
    )

    app.include_router(onboarding.router)
    app.include_router(dashboard.router)
    app.include_router(jobs.router)
    app.include_router(discover.router)
    app.include_router(applications.router)
    app.include_router(resume.router)
    app.include_router(profile.router)
    app.include_router(answers.router)
    app.include_router(sponsorship.router)
    app.include_router(settings_route.router)
    app.include_router(logs.router)
    app.include_router(about.router)

    @app.get("/health")
    async def health():
        return {"status": "ok", "version": VERSION}

    @app.get("/")
    async def root():
        if not is_onboarded():
            return RedirectResponse(url="/onboarding", status_code=303)
        return RedirectResponse(url="/dashboard", status_code=303)

    return app
