"""Visa / Sponsorship page: your own locked work-authorization facts, plus
the employer sponsor_history table and CSV import (spec section 19)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.config import load_profile, save_profile
from app.sponsorship.h1b_history import import_employer_dataset
from app.utils.paths import H1B_USER_CSV_PATH, ensure_user_data_dirs
from app.web.deps import get_conn
from modules import eu as eu_module
from modules import us as us_module

router = APIRouter(prefix="/sponsorship", tags=["sponsorship"])


def _tristate(value) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return "unknown"


@router.get("")
async def sponsorship_page(request: Request, conn=Depends(get_conn)):
    profile = load_profile(required=False) or {}
    history_rows = conn.execute(
        "SELECT * FROM sponsor_history ORDER BY confidence DESC NULLS LAST, company_name"
    ).fetchall()
    return request.app.state.templates.TemplateResponse(
        "sponsorship.html",
        {
            "request": request, "profile": profile, "tristate": _tristate,
            "us_questions": us_module.work_authorization_questions(),
            "eu_questions": eu_module.work_authorization_questions(),
            "history_rows": history_rows,
            "import_message": request.query_params.get("message"),
        },
    )


def _parse_tristate(value: str | None) -> bool | None:
    if value == "yes":
        return True
    if value == "no":
        return False
    return None


@router.post("")
async def sponsorship_save(request: Request):
    form = await request.form()
    profile = load_profile(required=False) or {}
    for key in (
        "us_citizen", "authorized_to_work_in_us", "require_sponsorship",
        "eu_citizen", "authorized_to_work_in_eu", "willing_to_relocate",
    ):
        profile[key] = _parse_tristate(form.get(key))
    save_profile(profile)
    return RedirectResponse(url="/sponsorship", status_code=303)


@router.post("/import-h1b")
async def import_h1b(request: Request, csv_file: UploadFile, conn=Depends(get_conn)):
    content = await csv_file.read()
    ensure_user_data_dirs()
    H1B_USER_CSV_PATH.write_bytes(content)
    summary = import_employer_dataset(conn, H1B_USER_CSV_PATH, source_label=csv_file.filename)
    message = (
        f"{summary.source_format} format detected. Imported/updated {summary.employers_updated} "
        f"employer record(s) from {summary.rows_processed} row(s)."
    )
    if summary.warnings:
        message += " Warnings: " + "; ".join(summary.warnings)
    return RedirectResponse(url=f"/sponsorship?message={message}", status_code=303)
