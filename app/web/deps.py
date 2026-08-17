"""Shared FastAPI dependencies and small in-process job-tracking state.

Discovery and assisted-application runs happen in a background thread
(they can take a while - real network calls / a real browser) and the web
UI polls a tiny in-memory status dict via HTMX rather than blocking a
request for the whole run. This is intentionally NOT a task queue/Celery -
OpenApply is a single-user local app with one server process, so a plain
dict guarded by a lock is enough and keeps the dependency footprint small.
"""
from __future__ import annotations

import sqlite3
import threading
from typing import Any, Iterator

from app.config import is_onboarded, load_settings
from app.database import db

_jobs_lock = threading.Lock()
_background_jobs: dict[str, dict[str, Any]] = {}


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = db.get_connection()
    db.init_db(conn)
    try:
        yield conn
    finally:
        conn.close()


def get_settings_dict() -> dict:
    return load_settings()


def onboarding_required() -> bool:
    return not is_onboarded()


def register_background_job(job_id: str, kind: str) -> None:
    with _jobs_lock:
        _background_jobs[job_id] = {"kind": kind, "status": "RUNNING", "detail": "", "result": None}


def update_background_job(job_id: str, **fields: Any) -> None:
    with _jobs_lock:
        if job_id in _background_jobs:
            _background_jobs[job_id].update(fields)


def get_background_job(job_id: str) -> dict[str, Any] | None:
    with _jobs_lock:
        job = _background_jobs.get(job_id)
        return dict(job) if job else None


def latest_background_job(kind: str) -> dict[str, Any] | None:
    with _jobs_lock:
        matches = [dict(v, id=k) for k, v in _background_jobs.items() if v.get("kind") == kind]
    return matches[-1] if matches else None
