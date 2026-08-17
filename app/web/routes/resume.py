"""Resume page: view the master resume, download it directly, promote
profile.json into a real master_resume.json (per-track summaries / bullet
keyword tags), and download previously-generated tailored resumes."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, RedirectResponse
from starlette.exceptions import HTTPException

from app.config import load_profile
from app.resumes.resume_builder import (
    MASTER_RESUME_PATH, load_master_resume, render_docx, render_pdf, render_markdown, tailor_resume,
)
from app.utils.paths import GENERATED_DIR

router = APIRouter(prefix="/resume", tags=["resume"])

_BLANK_JOB = {"company": "", "title": "", "description": "", "requirements": ""}


@router.get("")
async def resume_page(request: Request):
    profile = load_profile(required=False) or {}
    try:
        master = load_master_resume()
    except FileNotFoundError:
        master = None

    generated: list[dict] = []
    if GENERATED_DIR.exists():
        for company_dir in sorted(GENERATED_DIR.iterdir()):
            if not company_dir.is_dir():
                continue
            for job_dir in sorted(company_dir.iterdir()):
                if not job_dir.is_dir():
                    continue
                files = {f.suffix.lstrip("."): f.name for f in job_dir.glob("resume.*")}
                if files:
                    generated.append({"company": company_dir.name, "job": job_dir.name, "files": files})

    return request.app.state.templates.TemplateResponse(
        "resume.html",
        {
            "request": request, "master": master, "profile": profile,
            "generated": generated, "has_master_file": MASTER_RESUME_PATH.exists(),
        },
    )


@router.post("/save-as-master")
async def save_as_master(request: Request):
    """Writes the profile-derived resume structure to
    user_data/resumes/master_resume.json so per-track summaries / bullet
    keyword tags can be added by hand later - still 100% real content, just
    materialized instead of synthesized on the fly."""
    master = load_master_resume()  # falls back to synthesizing from profile.json
    MASTER_RESUME_PATH.parent.mkdir(parents=True, exist_ok=True)
    MASTER_RESUME_PATH.write_text(json.dumps(master, indent=2, ensure_ascii=False), encoding="utf-8")
    return RedirectResponse(url="/resume", status_code=303)


@router.get("/download/master.{fmt}")
async def download_master(fmt: str):
    if fmt not in ("md", "docx", "pdf"):
        raise HTTPException(400, "Unsupported format")
    profile = load_profile(required=True)
    master = load_master_resume()
    tailored = tailor_resume(master, _BLANK_JOB, profile=profile)

    if fmt == "md":
        out_path = GENERATED_DIR / "_master.md"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_markdown(tailored), encoding="utf-8")
    elif fmt == "docx":
        out_path = render_docx(tailored, GENERATED_DIR / "_master.docx")
    else:
        out_path = render_pdf(tailored, GENERATED_DIR / "_master.pdf")

    return FileResponse(out_path, filename=f"resume.{fmt}")


@router.get("/download/{company}/{job}/{filename}")
async def download_generated(company: str, job: str, filename: str):
    # Path traversal guard: resolve and confirm the final path is still
    # inside GENERATED_DIR before serving anything.
    candidate = (GENERATED_DIR / company / job / filename).resolve()
    if GENERATED_DIR.resolve() not in candidate.parents or not candidate.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(candidate, filename=filename)
