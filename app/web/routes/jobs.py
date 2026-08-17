from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from starlette.exceptions import HTTPException

from app.config import load_profile, load_settings
from app.cover_letter.generator import generate_cover_letter
from app.database import db
from app.resumes.resume_builder import load_master_resume, save_tailored_resume
from app.web.deps import get_conn

router = APIRouter(prefix="/jobs", tags=["jobs"])

STATUS_FILTERS = ["NEW", "REVIEWED", "SHORTLISTED", "READY_TO_APPLY", "WAITING_USER", "APPLIED", "ARCHIVED"]


@router.get("")
async def job_list(request: Request, conn=Depends(get_conn)):
    status = request.query_params.get("status") or None
    min_score = request.query_params.get("min_score")
    min_score = int(min_score) if min_score and min_score.isdigit() else None

    jobs = db.list_jobs(conn, status=status, min_score=min_score, limit=200)
    return request.app.state.templates.TemplateResponse(
        "jobs/list.html",
        {
            "request": request, "jobs": jobs, "status_filters": STATUS_FILTERS,
            "current_status": status, "min_score": min_score,
        },
    )


@router.get("/{job_id}")
async def job_detail(request: Request, job_id: int, conn=Depends(get_conn)):
    job = db.get_job(conn, job_id)
    if not job:
        raise HTTPException(404, f"Job {job_id} not found")
    application = db.get_application_for_job(conn, job_id)
    return request.app.state.templates.TemplateResponse(
        "jobs/detail.html", {"request": request, "job": job, "application": application}
    )


@router.post("/{job_id}/archive")
async def archive_job(job_id: int, conn=Depends(get_conn)):
    db.update_job(conn, job_id, {"status": "ARCHIVED", "rejection_reason": "Archived by user"})
    return RedirectResponse(url=f"/jobs/{job_id}", status_code=303)


@router.post("/{job_id}/shortlist")
async def shortlist_job(job_id: int, conn=Depends(get_conn)):
    db.update_job(conn, job_id, {"status": "SHORTLISTED"})
    return RedirectResponse(url=f"/jobs/{job_id}", status_code=303)


@router.post("/{job_id}/prepare")
async def prepare_application(job_id: int, conn=Depends(get_conn)):
    """Tailor a resume + draft a cover letter for this job and create an
    `applications` row. Fast/synchronous - no browser involved yet (that's
    the separate "Launch Assisted Fill" step on the application page)."""
    job_row = db.get_job(conn, job_id)
    if not job_row:
        raise HTTPException(404, f"Job {job_id} not found")

    profile = load_profile(required=True)
    job = dict(job_row)

    master_resume = load_master_resume()
    paths = save_tailored_resume(job, master_resume, profile=profile)
    cover_letter = generate_cover_letter(job, master_resume, profile, use_ai_polish=True)
    cover_letter_path = paths["dir"] / "cover_letter.txt"
    cover_letter_path.write_text(cover_letter, encoding="utf-8")

    existing = db.get_application_for_job(conn, job_id)
    if existing:
        application_id = existing["id"]
    else:
        application_id = db.create_application(conn, job_id, load_settings().get("default_mode", "ASSISTED"))

    db.update_application(conn, application_id, {
        "resume_path": str(paths["markdown"]),
        "cover_letter_path": str(cover_letter_path),
        "status": "PREPARING",
    })
    db.update_job(conn, job_id, {"status": "READY_TO_APPLY"})

    return RedirectResponse(url=f"/applications/{application_id}", status_code=303)


@router.post("/shortlist-run")
async def run_shortlist(conn=Depends(get_conn)):
    """Promote REVIEWED jobs at/above minimum_match_score to SHORTLISTED -
    same rule main.py's `shortlist` CLI command uses."""
    settings = load_settings()
    threshold = settings.get("minimum_match_score", 40)
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "UPDATE jobs SET status = 'SHORTLISTED', updated_at = ? "
        "WHERE status = 'REVIEWED' AND match_score >= ?", (now, threshold),
    )
    conn.commit()
    return RedirectResponse(url="/jobs?status=SHORTLISTED", status_code=303)
