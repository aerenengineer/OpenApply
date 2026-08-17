from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.config import is_onboarded
from app.dashboard.terminal import compute_stats
from app.database import db
from app.web.deps import get_conn

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def dashboard(request: Request, conn=Depends(get_conn)):
    stats = compute_stats(conn)
    applications = db.list_applications(conn)
    app_status_counts: dict[str, int] = {}
    for a in applications:
        app_status_counts[a["status"]] = app_status_counts.get(a["status"], 0) + 1

    return request.app.state.templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "stats": stats,
            "app_status_counts": app_status_counts,
            "onboarded": is_onboarded(),
            "just_onboarded": request.query_params.get("onboarded") == "1",
        },
    )
