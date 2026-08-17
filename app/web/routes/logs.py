"""Logs page: tails app.log / actions.log. Both are already scrubbed of
secrets/passwords/tokens at write time (app/utils/logger.py's _scrub), so
nothing extra is redacted here."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.utils.paths import ACTIONS_LOG_PATH, APP_LOG_PATH

router = APIRouter(prefix="/logs", tags=["logs"])


def _tail(path, n=200) -> list[str]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[-n:]


@router.get("")
async def logs_page(request: Request):
    return request.app.state.templates.TemplateResponse(
        "logs.html",
        {
            "request": request,
            "app_log": _tail(APP_LOG_PATH),
            "actions_log": _tail(ACTIONS_LOG_PATH),
        },
    )
