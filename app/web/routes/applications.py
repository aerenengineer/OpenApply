"""Application preparation, the Playwright-assisted fill flow, and the
application tracker.

Prepare Application (synchronous - just file generation, fast):
  1. tailor a resume from the master resume for this job
  2. generate a cover letter draft
  3. create an `applications` row (status=PREPARING)

Launch Assisted Fill (background thread - opens a real, visible browser):
  runs app.application_engine.application_state.run_assisted_application,
  which fills what it confidently can and STOPS before Submit. The result
  (filled fields, unknown questions) is stored on the application row for
  the user to review on this page - nothing is ever auto-submitted here.
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from starlette.exceptions import HTTPException

from app.config import load_answers, load_profile, load_settings
from app.cover_letter.generator import generate_cover_letter
from app.database import db
from app.resumes.resume_builder import load_master_resume, save_tailored_resume
from app.web.deps import get_conn, get_background_job, register_background_job, update_background_job

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("")
async def application_list(request: Request, conn=Depends(get_conn)):
    status = request.query_params.get("status") or None
    applications = db.list_applications(conn, status=status)
    return request.app.state.templates.TemplateResponse(
        "applications/list.html",
        {
            "request": request, "applications": applications, "current_status": status,
            "statuses": db.APPLICATION_STATUSES,
        },
    )


@router.get("/{application_id}")
async def application_detail(request: Request, application_id: int, conn=Depends(get_conn)):
    application = db.get_application(conn, application_id)
    if not application:
        raise HTTPException(404, f"Application {application_id} not found")
    job = db.get_job(conn, application["job_id"])
    filled_fields = json.loads(application["filled_fields"]) if application["filled_fields"] else []
    unknown_questions = json.loads(application["unknown_questions"]) if application["unknown_questions"] else []
    bg_job = get_background_job(request.query_params.get("job_id", "")) if request.query_params.get("job_id") else None
    return request.app.state.templates.TemplateResponse(
        "applications/detail.html",
        {
            "request": request, "application": application, "job": job,
            "filled_fields": filled_fields, "unknown_questions": unknown_questions,
            "statuses": db.APPLICATION_STATUSES, "bg_job": bg_job,
        },
    )


@router.post("/{application_id}/status")
async def update_status(application_id: int, status: str = Form(...), conn=Depends(get_conn)):
    if status not in db.APPLICATION_STATUSES:
        raise HTTPException(400, f"Invalid status {status!r}")
    db.update_application(conn, application_id, {"status": status})
    application = db.get_application(conn, application_id)
    if status == "APPLIED":
        db.update_job(conn, application["job_id"], {"status": "APPLIED"})
    return RedirectResponse(url=f"/applications/{application_id}", status_code=303)


@router.post("/{application_id}/notes")
async def update_notes(application_id: int, notes: str = Form(""), conn=Depends(get_conn)):
    db.update_application(conn, application_id, {"notes": notes})
    return RedirectResponse(url=f"/applications/{application_id}", status_code=303)


def _run_assisted_fill_in_background(bg_id: str, application_id: int, job: dict, profile: dict) -> None:
    from app.application_engine.application_state import run_assisted_application
    from app.database import db as db_module

    answers = load_answers()
    settings = load_settings()
    resume_path = job.get("_resume_path")
    cover_letter_text = job.get("_cover_letter_text")

    try:
        review = run_assisted_application(
            job, profile, answers, settings,
            resume_path=resume_path, cover_letter_text=cover_letter_text,
        )
    except Exception as exc:  # noqa: BLE001 - always surface to the UI, never crash the thread silently
        update_background_job(bg_id, status="ERROR", detail=str(exc))
        return

    conn = db_module.get_connection()
    try:
        db_module.update_application(conn, application_id, {
            "unknown_questions": json.dumps(review.unknown_questions),
            "filled_fields": json.dumps([asdict(f) for f in review.filled_fields]),
            "state": review.status,
            "status": "READY" if review.status == "READY_FOR_USER_REVIEW" else "PREPARING",
        })
    finally:
        conn.close()

    update_background_job(bg_id, status="DONE", detail=review.message, result=review.status)


@router.post("/{application_id}/launch")
async def launch_assisted_fill(application_id: int, conn=Depends(get_conn)):
    """Open a real, visible Playwright browser, fill what it confidently
    can, and stop before Submit. Runs in a background thread so the request
    returns immediately; the application page polls for completion."""
    application = db.get_application(conn, application_id)
    if not application:
        raise HTTPException(404, f"Application {application_id} not found")
    job_row = db.get_job(conn, application["job_id"])
    profile = load_profile(required=True)

    job = dict(job_row)
    job["_resume_path"] = application["resume_path"]
    if application["cover_letter_path"]:
        from pathlib import Path
        cl_path = Path(application["cover_letter_path"])
        job["_cover_letter_text"] = cl_path.read_text(encoding="utf-8") if cl_path.exists() else None
    else:
        job["_cover_letter_text"] = None

    bg_id = f"apply-{application_id}-{uuid.uuid4().hex[:8]}"
    register_background_job(bg_id, kind="assisted_fill")
    thread = threading.Thread(
        target=_run_assisted_fill_in_background, args=(bg_id, application_id, job, profile), daemon=True,
    )
    thread.start()

    return RedirectResponse(url=f"/applications/{application_id}?job_id={bg_id}", status_code=303)


@router.get("/background/{bg_id}")
async def background_status(bg_id: str):
    """Polled by the application detail page (plain JS interval) while a
    background fill is running."""
    job = get_background_job(bg_id)
    if not job:
        raise HTTPException(404, "Unknown background job")
    return job
