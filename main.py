#!/usr/bin/env python
"""OpenApply - CLI entry point (legacy/power-user interface; the primary UX is the web app -- run `python main.py web` or start.bat).

    python main.py web                   (primary UX - also what start.bat runs)
    python main.py discover
    python main.py analyze
    python main.py shortlist
    python main.py dashboard
    python main.py apply --job-id 123
    python main.py apply-ready
    python main.py export
    python main.py import-h1b [--path some_file.csv]
    python main.py import-cv --path path/to/your_resume.pdf

Run with no arguments (or `python main.py`) to see this help. start.bat
wraps these in an interactive menu.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from app.config import load_answers, load_settings
from app.config import load_profile as _load_profile_or_none
from app.database import db
from app.dashboard.terminal import render_dashboard
from app.matching.keywords import role_title_keywords
from app.matching.rejection import evaluate_hard_rejection
from app.matching.scoring import compute_match, format_match_summary
from app.providers import ProviderStatus, get_enabled_providers
from app.sponsorship.classifier import analyze_sponsorship
from app.sponsorship.h1b_history import import_default_csv
from app.utils.logger import get_logger, log_action
from app.utils.geography import classify_location_country
from app.utils.paths import EXPORTS_DIR, UPLOADS_DIR, ensure_user_data_dirs
from app.utils.text import extract_experience_years, guess_job_level

ROOT_DIR = Path(__file__).resolve().parent
REPORTS_DIR = EXPORTS_DIR

console = Console()
logger = get_logger("main")


# ---------------------------------------------------------------------------
# config loading
# ---------------------------------------------------------------------------

def load_profile(required: bool = True) -> dict | None:
    profile = _load_profile_or_none(required=False)
    if profile is None and required:
        console.print("[bold red]user_data/profile.json not found.[/bold red]")
        console.print(
            "Run the web app (start.bat) and complete onboarding first, or run "
            "'python main.py import-cv --path your_resume.pdf' and copy the reviewed "
            "draft into user_data/profile.json yourself."
        )
        sys.exit(1)
    return profile


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def cmd_discover(args):
    settings = load_settings()
    conn = db.get_connection()
    db.init_db(conn)
    role_keywords = role_title_keywords(settings.get("target_roles", []))

    providers = get_enabled_providers(settings)
    total_new = 0
    for provider in providers:
        console.print(f"[bold]Discovering via {provider.name}[/bold] (status: {provider.status})")
        result = provider.search(role_keywords, settings)

        if result.status == ProviderStatus.USER_ACTION_REQUIRED:
            console.print(f"  [bold yellow]USER ACTION REQUIRED[/bold yellow] - {result.message}")
            continue
        if result.status == ProviderStatus.NOT_IMPLEMENTED:
            console.print(f"  [dim]NOT_IMPLEMENTED - {result.message}[/dim]")
            continue
        if result.message:
            console.print(f"  [dim]{result.message}[/dim]")

        new_count = 0
        for job in result.jobs:
            dup = db.find_duplicate_job(conn, job.url, job.company, job.title, job.location)
            if dup:
                continue
            db.insert_job(conn, job.model_dump())
            new_count += 1
        console.print(f"  -> {len(result.jobs)} matched, {new_count} new")
        log_action(provider=provider.name, action="discover", result=result.status,
                   found=len(result.jobs), new=new_count)
        total_new += new_count

    console.print(f"\n[bold green]Discovery complete.[/bold green] {total_new} new job(s) added.")
    conn.close()


def cmd_analyze(args):
    settings = load_settings()
    profile = load_profile()
    conn = db.get_connection()
    db.init_db(conn)
    import_default_csv(conn)  # picks up data/h1b_employers.csv if present

    jobs = db.list_jobs(conn, status="NEW")
    console.print(f"Analyzing {len(jobs)} new job(s)...")

    reviewed, archived = 0, 0
    for row in jobs:
        job = dict(row)
        history = db.get_sponsor_history(conn, job["company"])
        analysis = analyze_sponsorship(job.get("description", ""), job.get("requirements", ""), history, settings)
        country_status = classify_location_country(job.get("location"))
        target_regions = settings.get("target_regions", ["US"])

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
            "sponsorship_status": analysis.status,
            "sponsorship_confidence": analysis.confidence,
            "sponsorship_reasoning": analysis.reasoning,
            "citizenship_required": int(analysis.citizenship_required),
            "clearance_required": int(analysis.clearance_required),
            "us_persons_only": int(analysis.us_persons_only),
            "country": country_status,
            "experience_min": exp_min,
            "experience_max": exp_max,
            "job_level": job_level,
        }

        if rejection_reason:
            update_fields["status"] = "ARCHIVED"
            update_fields["rejection_reason"] = rejection_reason
            update_fields["match_score"] = 0
            archived += 1
        else:
            job.update(update_fields)
            match = compute_match(job, profile)
            update_fields["match_score"] = match.score
            update_fields["match_reasoning"] = format_match_summary(job, match, analysis.confidence)
            update_fields["status"] = "REVIEWED"
            reviewed += 1

        db.update_job(conn, job["id"], update_fields)

    console.print(f"[bold green]Analysis complete.[/bold green] {reviewed} reviewed, {archived} auto-rejected.")
    log_action(action="analyze", result="OK", reviewed=reviewed, archived=archived)
    conn.close()


def cmd_shortlist(args):
    settings = load_settings()
    conn = db.get_connection()
    db.init_db(conn)
    threshold = settings.get("minimum_match_score", 70)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    conn.execute(
        "UPDATE jobs SET status = 'SHORTLISTED', updated_at = ? "
        "WHERE status = 'REVIEWED' AND match_score >= ?", (now, threshold),
    )
    conn.commit()

    jobs = db.list_jobs(conn, status=["SHORTLISTED", "READY_TO_APPLY"], order_by="match_score DESC")
    table = Table(title=f"Shortlist (match >= {threshold})", show_header=True, header_style="bold")
    table.add_column("ID", width=5)
    table.add_column("Title")
    table.add_column("Company")
    table.add_column("Location")
    table.add_column("Match", justify="right")
    table.add_column("Sponsorship")
    table.add_column("Status")
    for job in jobs:
        table.add_row(
            str(job["id"]), job["title"], job["company"], job["location"] or "-",
            f"{job['match_score']}%" if job["match_score"] is not None else "-",
            job["sponsorship_status"], job["status"],
        )
    console.print(table)
    if not jobs:
        console.print("[dim]No jobs meet the shortlist threshold yet. Run discover -> analyze first.[/dim]")
    conn.close()


def cmd_dashboard(args):
    conn = db.get_connection()
    db.init_db(conn)
    render_dashboard(conn, console)
    conn.close()


def _prepare_application_materials(job_row, profile: dict, master_resume: dict):
    from app.cover_letter.generator import generate_cover_letter
    from app.resumes.resume_builder import save_tailored_resume

    job = dict(job_row)
    paths = save_tailored_resume(job, master_resume, profile=profile)
    cover_letter = generate_cover_letter(job, master_resume, profile, use_ai_polish=True)
    cover_letter_path = paths["dir"] / "cover_letter.txt"
    cover_letter_path.write_text(cover_letter, encoding="utf-8")
    return paths, cover_letter


def _print_review(review) -> None:
    console.print()
    console.rule(f"[bold]{review.company} - {review.title}[/bold]")
    console.print(f"Location: {review.location}")
    console.print(f"Application URL: {review.application_url}")
    console.print(f"Match score: {review.match_score}")
    console.print(f"Sponsorship: {review.sponsorship_status} ({review.sponsorship_confidence}%)")
    console.print(f"Resume: {review.resume_path}")
    console.print(f"Cover letter prepared: {'yes' if review.cover_letter_text else 'no'}")
    console.print()

    table = Table(title="Detected Form Fields", show_header=True, header_style="bold")
    table.add_column("Label")
    table.add_column("Canonical")
    table.add_column("Tier")
    table.add_column("Resolution")
    table.add_column("Filled")
    for f in review.filled_fields:
        table.add_row((f.label or "")[:50], f.canonical_key or "-", f.risk_tier, f.resolution,
                       "yes" if f.filled else "no")
    console.print(table)

    if review.unknown_questions:
        console.print(f"\n[bold yellow]Unknown / user-action questions ({len(review.unknown_questions)}):[/bold yellow]")
        for q in review.unknown_questions:
            console.print(f"  - {q}")

    console.print(f"\n[bold]Status: {review.status}[/bold]")
    if review.message:
        console.print(review.message)
    console.print("\n[bold]No submit button was clicked.[/bold] Review everything above in the open browser "
                  "window, then submit yourself.")


def cmd_apply(args):
    settings = load_settings()
    profile = load_profile()
    answers = load_answers()
    conn = db.get_connection()
    db.init_db(conn)

    job_row = db.get_job(conn, args.job_id)
    if not job_row:
        console.print(f"[red]No job with id {args.job_id}[/red]")
        conn.close()
        return

    from app.application_engine.application_state import run_assisted_application
    from app.resumes.resume_builder import load_master_resume

    master_resume = load_master_resume()
    paths, cover_letter = _prepare_application_materials(job_row, profile, master_resume)

    application_id = db.create_application(conn, job_row["id"], settings.get("default_mode", "ASSISTED"))

    review = run_assisted_application(
        dict(job_row), profile, answers, settings,
        resume_path=paths["markdown"], cover_letter_text=cover_letter,
    )
    _print_review(review)

    db.update_application(conn, application_id, {
        "resume_path": str(paths["markdown"]),
        "cover_letter_path": str(paths["dir"] / "cover_letter.txt"),
        "unknown_questions": json.dumps(review.unknown_questions),
        "state": review.status,
    })

    new_status = "READY_TO_APPLY" if review.status == "READY_FOR_USER_REVIEW" else "WAITING_USER"
    db.update_job(conn, job_row["id"], {"status": new_status})
    conn.close()


def cmd_apply_ready(args):
    conn = db.get_connection()
    db.init_db(conn)
    jobs = db.list_jobs(conn, status="SHORTLISTED")
    conn.close()

    if not jobs:
        console.print("No SHORTLISTED jobs to process. Run 'python main.py shortlist' first.")
        return

    console.print(f"Processing {len(jobs)} shortlisted job(s) in ASSISTED mode...")
    for job in jobs:
        args.job_id = job["id"]
        cmd_apply(args)


def _format_salary(j) -> str:
    if j["salary_min"] and j["salary_max"]:
        return f"{j['salary_min']:.0f}-{j['salary_max']:.0f} {j['currency'] or ''}".strip()
    return ""


def _format_experience(j) -> str:
    if j["experience_min"] is not None:
        return f"{j['experience_min']}+" if j["experience_max"] is None else f"{j['experience_min']}-{j['experience_max']}"
    return ""


def cmd_export(args):
    import pandas as pd

    conn = db.get_connection()
    db.init_db(conn)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    all_jobs = db.list_jobs(conn)
    rows = [{
        "company": j["company"], "position": j["title"], "location": j["location"],
        "salary": _format_salary(j), "visa_status": j["sponsorship_status"],
        "visa_confidence": j["sponsorship_confidence"], "match_score": j["match_score"],
        "experience": _format_experience(j), "source": j["source"],
        "application_url": j["canonical_application_url"] or j["url"], "status": j["status"],
    } for j in all_jobs]

    columns = ["company", "position", "location", "salary", "visa_status", "visa_confidence",
               "match_score", "experience", "source", "application_url", "status"]
    pd.DataFrame(rows, columns=columns).to_csv(REPORTS_DIR / "jobs.csv", index=False)

    applied_rows = [r for r in rows if r["status"] in ("APPLIED", "INTERVIEW", "REJECTED")]
    pd.DataFrame(applied_rows, columns=columns).to_csv(REPORTS_DIR / "applied.csv", index=False)

    console.print(f"[bold green]Exported[/bold green] {len(rows)} job(s) -> reports/jobs.csv, "
                  f"{len(applied_rows)} applied -> reports/applied.csv")
    conn.close()


def cmd_import_h1b(args):
    from app.sponsorship.h1b_history import import_employer_dataset

    conn = db.get_connection()
    db.init_db(conn)
    path = Path(args.path) if args.path else None

    if path:
        summary = import_employer_dataset(conn, path)
        console.print(f"[bold]{summary.source_format}[/bold] format detected.")
        for warning in summary.warnings:
            console.print(f"  [yellow]! {warning}[/yellow]")
        console.print(f"Imported/updated {summary.employers_updated} employer record(s) "
                       f"from {summary.rows_processed} row(s).")
    else:
        count = import_default_csv(conn)
        console.print(f"Imported/updated {count} employer sponsor_history record(s) from data/h1b_employers.csv.")
    conn.close()


def cmd_web(args):
    import uvicorn

    from app.web.server import create_app

    host = args.host or "127.0.0.1"
    port = args.port or 8765
    console.print(f"[bold green]OpenApply[/bold green] starting at http://{host}:{port}")
    uvicorn.run(create_app(), host=host, port=port, log_level="warning")


def cmd_import_cv(args):
    from app.resumes.cv_importer import (
        EmptyExtractionError,
        UnsupportedResumeFormat,
        build_master_resume_draft,
        build_profile_draft,
        extract_text,
    )

    path = Path(args.path)
    if not path.exists():
        console.print(f"[red]File not found: {path}[/red]")
        return

    try:
        text = extract_text(path)
    except (UnsupportedResumeFormat, EmptyExtractionError) as exc:
        console.print(f"[red]{exc}[/red]")
        return

    profile_draft = build_profile_draft(text, path.name)
    master_draft = build_master_resume_draft(text, path.name)

    ensure_user_data_dirs()
    profile_out = Path(args.profile_out) if args.profile_out else UPLOADS_DIR / "profile_draft.json"
    master_out = Path(args.master_out) if args.master_out else UPLOADS_DIR / "master_resume_draft.json"
    profile_out.parent.mkdir(parents=True, exist_ok=True)
    master_out.parent.mkdir(parents=True, exist_ok=True)

    profile_out.write_text(json.dumps(profile_draft, indent=2, ensure_ascii=False), encoding="utf-8")
    master_out.write_text(json.dumps(master_draft, indent=2, ensure_ascii=False), encoding="utf-8")

    console.print(f"[bold green]Draft written:[/bold green] {profile_out}")
    console.print(f"[bold green]Draft written:[/bold green] {master_out}")
    console.print()
    console.print(
        "[bold yellow]This is a DRAFT, not something the app will use as-is.[/bold yellow] "
        "Text extraction cannot reliably tell a job title from a bullet point - open both files, "
        "fix any mistakes, fill in the locked eligibility fields (require_sponsorship, "
        "authorized_to_work_in_us, us_citizen, willing_to_relocate - never guessed for you), "
        "restructure the raw education/experience/projects blocks into real entries, then copy "
        "the corrected content into user_data/profile.json and user_data/resumes/master_resume.json "
        "yourself (or use the web app's Upload Resume onboarding flow, which walks through this "
        "review step interactively). Nothing here is read by discover/analyze/apply until you do that."
    )


# ---------------------------------------------------------------------------
# CLI wiring
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="main.py", description="OpenApply")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("discover", help="Find new job postings from enabled providers")
    sub.add_parser("analyze", help="Sponsorship analysis, hard filters, and match scoring for NEW jobs")
    sub.add_parser("shortlist", help="Promote high-scoring REVIEWED jobs and show the shortlist")
    sub.add_parser("dashboard", help="Show the terminal dashboard")
    sub.add_parser("export", help="Export reports/jobs.csv and reports/applied.csv")
    sub.add_parser("apply-ready", help="Run the ASSISTED application flow for every shortlisted job")

    apply_parser = sub.add_parser("apply", help="Run the ASSISTED application flow for one job")
    apply_parser.add_argument("--job-id", type=int, required=True)

    import_parser = sub.add_parser(
        "import-h1b",
        help="Import an H-1B employer dataset (simple CSV, USCIS Employer Data Hub, or DOL LCA) into sponsor_history",
    )
    import_parser.add_argument("--path", type=str, default=None)

    import_cv_parser = sub.add_parser(
        "import-cv", help="Extract a reviewable DRAFT profile/resume from a real CV file (PDF/DOCX/TXT/MD)",
    )
    import_cv_parser.add_argument("--path", type=str, required=True)
    import_cv_parser.add_argument("--profile-out", type=str, default=None)
    import_cv_parser.add_argument("--master-out", type=str, default=None)

    web_parser = sub.add_parser("web", help="Start the OpenApply web app (the primary UX)")
    web_parser.add_argument("--host", type=str, default="127.0.0.1")
    web_parser.add_argument("--port", type=int, default=8765)

    return parser


COMMANDS = {
    "discover": cmd_discover,
    "analyze": cmd_analyze,
    "shortlist": cmd_shortlist,
    "dashboard": cmd_dashboard,
    "apply": cmd_apply,
    "apply-ready": cmd_apply_ready,
    "export": cmd_export,
    "import-h1b": cmd_import_h1b,
    "import-cv": cmd_import_cv,
    "web": cmd_web,
}


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    COMMANDS[args.command](args)


if __name__ == "__main__":
    main()
