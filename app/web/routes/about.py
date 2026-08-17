from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/about", tags=["about"])


@router.get("")
async def about_page(request: Request):
    return request.app.state.templates.TemplateResponse("about.html", {"request": request})
