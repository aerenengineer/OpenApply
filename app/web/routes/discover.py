"""Discover page: triggers the same discover -> analyze pipeline main.py's
CLI commands use, in a background thread (some providers make real network
calls, which can take a while), and lets the user manage the custom company
list.
"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from app.config import load_custom_companies, load_profile, load_settings, save_custom_companies
from app.database import db
from app.matching.keywords import role_title_keywords
from app.matching.rejection import evaluate_hard_rejection
from app.matching.scoring import compute_match, format_match_summary
from app.providers import ProviderStatus, get_enabled_providers
from app.sponsorship.classifier import analyze_sponsorship
from app.sponsorship.h1b_history import import_default_csv
from app.utils.geography import classify_location_country
from app.utils.logger import log_action
from app.utils.paths import COMPANY_CATALOG_PATH
from app.utils.text import extract_experience_years, guess_job_level
from app.web.deps import get_conn, get_background_job, latest_background_job, register_background_job, update_background_job

router = APIRouter(prefix="/discover", tags=["discover"])


def _run_discover_and_analyze(bg_id: str) -> None:
    from app.database import db as db_module

    conn = db_module.get_connection()
    db_module.init_db(conn)
    settings = load_settings()
    profile = load_profile(required=False) or {}
    summary = {"discovered": 0, "reviewed": 0, "archived": 0, "provider_log": []}

    try:
        role_keywords = role_title_keywords(settings.get("target_roles", []))
        for provider in get_enabled_providers(settings):
            update_background_job(bg_id, detail=f"Discovering via {provider.name}...")
            result = provider.search(role_keywords, settings)
            entry = {"provider": provider.name, "status": result.status, "message": result.message}
            if result.status == ProviderStatus.OK:
                new_count = 0
                for job in result.jobs:
                    dup = db_module.find_duplicate_job(conn, job.url, job.company, job.title, job.location)
                    if dup:
                        continue
                    db_module.insert_job(conn, job.model_dump())
                    new_count += 1
                entry["found"] = len(result.jobs)
                entry["new"] = new_count
                summary["discovered"] += new_count
                log_action(provider=provider.name, action="discover", result=result.status,
                           found=len(result.jobs), new=new_count)
            summary["provider_log"].append(entry)

        update_background_job(bg_id, detail="Analyzing new jobs...")
        import_default_csv(conn)
        target_regions = settings.get("target_regions", ["US"])
        for row in db_module.list_jobs(conn, status="NEW"):
            job = dict(row)
            history = db_module.get_sponsor_history(conn, job["company"])
            analysis = analyze_sponsorship(job.get("description", ""), job.get("requirements", ""), history, settings)
            country_status = classify_location_country(job.get("location"))

            rejection_reason = evaluate_hard_rejection(
                profile, analysis.status, analysis.citizenship_required,
                analysis.clearance_required, analysis.us_persons_only,
                eu_citizenship_required=analysis.eu_citizenship_required,
                country_status=country_status, target_regions=target_regions,
            )
            text = f"{job.get('description', '')}\n{job.get('requirements', '')}"
            exp_min, exp_max = extract_experience_years(text)
            job_level = guess_job_level(job.get("title", ""), text)

            update_fields = {
                "sponsorship_status": analysis.status, "sponsorship_confidence": analysis.confidence,
                "sponsorship_reasoning": analysis.reasoning,
                "citizenship_required": int(analysis.citizenship_required),
                "clearance_required": int(analysis.clearance_required),
                "us_persons_only": int(analysis.us_persons_only),
                "country": country_status, "experience_min": exp_min, "experience_max": exp_max,
                "job_level": job_level,
            }
            if rejection_reason:
                update_fields.update({"status": "ARCHIVED", "rejection_reason": rejection_reason, "match_score": 0})
                summary["archived"] += 1
            else:
                job.update(update_fields)
                match = compute_match(job, profile)
                update_fields["match_score"] = match.score
                update_fields["match_reasoning"] = format_match_summary(job, match, analysis.confidence)
                update_fields["status"] = "REVIEWED"
                summary["reviewed"] += 1
            db_module.update_job(conn, job["id"], update_fields)

        threshold = settings.get("minimum_match_score", 40)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn.execute(
            "UPDATE jobs SET status = 'SHORTLISTED', updated_at = ? "
            "WHERE status = 'REVIEWED' AND match_score >= ?", (now, threshold),
        )
        conn.commit()

        update_background_job(bg_id, status="DONE", detail="Done.", result=summary)
    except Exception as exc:  # noqa: BLE001
        update_background_job(bg_id, status="ERROR", detail=str(exc))
    finally:
        conn.close()


@router.get("")
async def discover_page(request: Request):
    settings = load_settings()
    providers = get_enabled_providers(settings)
    provider_status = [{"name": p.name, "status": p.status} for p in providers]
    catalog_count = 0
    if COMPANY_CATALOG_PATH.exists():
        import json
        catalog_count = len(json.loads(COMPANY_CATALOG_PATH.read_text(encoding="utf-8")).get("companies", []))
    custom = load_custom_companies()

    last_run = latest_background_job("discover")
    return request.app.state.templates.TemplateResponse(
        "discover.html",
        {
            "request": request, "providers": provider_status, "catalog_count": catalog_count,
            "custom_companies": custom.get("companies", []), "last_run": last_run,
        },
    )


@router.post("/run")
async def run_discover(request: Request):
    bg_id = f"discover-{uuid.uuid4().hex[:8]}"
    register_background_job(bg_id, kind="discover")
    thread = threading.Thread(target=_run_discover_and_analyze, args=(bg_id,), daemon=True)
    thread.start()
    return RedirectResponse(url=f"/discover?job_id={bg_id}", status_code=303)


@router.get("/status/{bg_id}")
async def discover_status(bg_id: str):
    job = get_background_job(bg_id)
    return job or {"status": "UNKNOWN"}


@router.post("/companies/add")
async def add_company(
    name: str = Form(...),
    provider_type: str = Form(...),
    ats_identifier: str = Form(""),
    careers_url: str = Form(""),
):
    data = load_custom_companies()
    companies = data.setdefault("companies", [])
    entry = {"name": name.strip(), "category": "custom"}
    token_field = {
        "greenhouse": "greenhouse_token", "lever": "lever_token",
        "ashby": "ashby_token", "smartrecruiters": "smartrecruiters_token",
    }.get(provider_type)
    if token_field and ats_identifier.strip():
        entry[token_field] = ats_identifier.strip()
    companies.append(entry)

    if provider_type == "company_careers" and careers_url.strip():
        data.setdefault("company_careers", []).append({
            "name": name.strip(), "careers_url": careers_url.strip(),
            "job_list_selector": "", "title_selector": "", "link_selector": "", "location_selector": "",
        })

    save_custom_companies(data)
    return RedirectResponse(url="/discover", status_code=303)


@router.post("/companies/{index}/remove")
async def remove_company(index: int):
    data = load_custom_companies()
    companies = data.get("companies", [])
    if 0 <= index < len(companies):
        companies.pop(index)
    save_custom_companies(data)
    return RedirectResponse(url="/discover", status_code=303)
