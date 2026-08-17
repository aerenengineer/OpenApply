"""SQLite access layer for OpenApply.

Deliberately plain sqlite3 (no ORM) - the schema is small and stable enough
that a thin, transparent data-access layer is easier to audit than an ORM
mapping layer, which matters for a tool that drives real job applications.
"""
from __future__ import annotations

import csv
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from rapidfuzz import fuzz

from app.utils.normalize import normalize_company_name
from app.utils.paths import DB_PATH
from app.database import migrations

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

DUPLICATE_SCORE_THRESHOLD = 92  # rapidfuzz token_sort_ratio, 0-100


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the web app's FastAPI dependency opens one
    # connection per request in a threadpool thread (sync dependency) and
    # hands it to the async route handler, which runs on the event loop
    # thread - each connection is still only ever used within that single
    # request's lifetime, never concurrently, so this is safe here.
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: Optional[sqlite3.Connection] = None) -> None:
    owns_conn = conn is None
    conn = conn or get_connection()
    try:
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema)
        conn.commit()
        migrations.run_migrations(conn)
    finally:
        if owns_conn:
            conn.close()


# ---------------------------------------------------------------------------
# jobs
# ---------------------------------------------------------------------------

def find_duplicate_job(conn: sqlite3.Connection, url: str, company: str, title: str,
                        location: Optional[str] = None) -> Optional[sqlite3.Row]:
    """Detect duplicates by exact URL first, then fuzzy company+title(+location)."""
    row = conn.execute("SELECT * FROM jobs WHERE url = ?", (url,)).fetchone()
    if row:
        return row

    normalized = normalize_company_name(company)
    candidates = conn.execute(
        "SELECT * FROM jobs WHERE normalized_company = ?", (normalized,)
    ).fetchall()

    target_key = f"{title} {location or ''}".strip().lower()
    for cand in candidates:
        cand_key = f"{cand['title']} {cand['location'] or ''}".strip().lower()
        score = fuzz.token_sort_ratio(target_key, cand_key)
        if score >= DUPLICATE_SCORE_THRESHOLD:
            return cand
    return None


def insert_job(conn: sqlite3.Connection, job: dict[str, Any]) -> int:
    """Insert a job dict (keys matching the jobs table). Returns the row id.

    Caller is expected to have already checked find_duplicate_job.
    """
    now = _now()
    job = dict(job)
    job.setdefault("normalized_company", normalize_company_name(job["company"]))
    job.setdefault("date_found", now)
    job.setdefault("sponsorship_status", "UNKNOWN")
    job.setdefault("sponsorship_confidence", 0)
    job.setdefault("status", "NEW")
    job["created_at"] = now
    job["updated_at"] = now

    columns = list(job.keys())
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT INTO jobs ({', '.join(columns)}) VALUES ({placeholders})"
    cur = conn.execute(sql, [job[c] for c in columns])
    conn.commit()
    return cur.lastrowid


def update_job(conn: sqlite3.Connection, job_id: int, fields: dict[str, Any]) -> None:
    if not fields:
        return
    fields = dict(fields)
    fields["updated_at"] = _now()
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    sql = f"UPDATE jobs SET {set_clause} WHERE id = ?"
    conn.execute(sql, [*fields.values(), job_id])
    conn.commit()


def get_job(conn: sqlite3.Connection, job_id: int) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()


def list_jobs(
    conn: sqlite3.Connection,
    status: Optional[str | Iterable[str]] = None,
    min_score: Optional[int] = None,
    order_by: str = "match_score DESC, date_found DESC",
    limit: Optional[int] = None,
) -> list[sqlite3.Row]:
    query = "SELECT * FROM jobs WHERE 1=1"
    params: list[Any] = []

    if status is not None:
        if isinstance(status, str):
            query += " AND status = ?"
            params.append(status)
        else:
            statuses = list(status)
            placeholders = ", ".join("?" for _ in statuses)
            query += f" AND status IN ({placeholders})"
            params.extend(statuses)

    if min_score is not None:
        query += " AND match_score >= ?"
        params.append(min_score)

    query += f" ORDER BY {order_by}"
    if limit:
        query += " LIMIT ?"
        params.append(limit)

    return conn.execute(query, params).fetchall()


# ---------------------------------------------------------------------------
# sponsor_history
# ---------------------------------------------------------------------------
#
# Company names in the wild ("Tesla Inc.", "Tesla, Inc.", "TESLA",
# "Tesla Motors") don't all collapse to one normalize_company_name() key -
# suffix-stripping alone turns "Tesla Motors" into "tesla motors", not
# "tesla", because "Motors" isn't a generic corporate suffix. Sponsor-history
# lookups additionally treat two normalized names as the same employer when
# they share a distinctive leading word (e.g. "tesla" / "tesla motors") or
# are otherwise a very close fuzzy match - deliberately fuzzier than the
# exact-match dedup used for jobs, per the project's employer-matching spec.

def _sponsor_key_matches(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    a_words, b_words = a.split(), b.split()
    if a_words and b_words and a_words[0] == b_words[0] and len(a_words[0]) >= 4:
        return True
    return fuzz.token_sort_ratio(a, b) >= 92


def _find_sponsor_history_row(conn: sqlite3.Connection, normalized: str) -> Optional[sqlite3.Row]:
    exact = conn.execute(
        "SELECT * FROM sponsor_history WHERE normalized_company_name = ?", (normalized,)
    ).fetchone()
    if exact:
        return exact
    for row in conn.execute("SELECT * FROM sponsor_history").fetchall():
        if _sponsor_key_matches(normalized, row["normalized_company_name"]):
            return row
    return None


def upsert_sponsor_history(conn: sqlite3.Connection, record: dict[str, Any]) -> None:
    normalized = record.get("normalized_company_name") or normalize_company_name(
        record["company_name"]
    )
    record = dict(record)
    record["normalized_company_name"] = normalized
    record.setdefault("last_checked", _now())

    existing = _find_sponsor_history_row(conn, normalized)

    if existing:
        # Keep the employer's first-seen normalized_company_name as the
        # stable grouping key rather than renaming it on every fuzzy-matched
        # import (e.g. importing "Tesla Motors" after "Tesla, Inc." updates
        # the existing "tesla" row's data without renaming it to "tesla motors").
        update_record = {k: v for k, v in record.items() if k != "normalized_company_name"}
        set_clause = ", ".join(f"{k} = ?" for k in update_record)
        conn.execute(
            f"UPDATE sponsor_history SET {set_clause} WHERE id = ?",
            [*update_record.values(), existing["id"]],
        )
    else:
        columns = list(record.keys())
        placeholders = ", ".join("?" for _ in columns)
        conn.execute(
            f"INSERT INTO sponsor_history ({', '.join(columns)}) VALUES ({placeholders})",
            [record[c] for c in columns],
        )
    conn.commit()


def get_sponsor_history(conn: sqlite3.Connection, company_name: str) -> Optional[sqlite3.Row]:
    normalized = normalize_company_name(company_name)
    return _find_sponsor_history_row(conn, normalized)


def import_h1b_csv(conn: sqlite3.Connection, csv_path: Path) -> int:
    """Import employer sponsorship history from a CSV file.

    Expected columns (header row): company_name, number_of_petitions,
    recent_petitions, latest_year, confidence, source.
    Designed to accept exports derived from official USCIS/DOL H-1B
    disclosure data. Unknown/missing columns are left blank rather than
    guessed.
    """
    count = 0
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            company_name = (row.get("company_name") or "").strip()
            if not company_name:
                continue

            def _int_or_none(value: Optional[str]):
                if value is None or value == "":
                    return None
                try:
                    return int(float(value))
                except ValueError:
                    return None

            record = {
                "company_name": company_name,
                "normalized_company_name": normalize_company_name(company_name),
                "h1b_history": 1,
                "number_of_petitions": _int_or_none(row.get("number_of_petitions")),
                "recent_petitions": _int_or_none(row.get("recent_petitions")),
                "latest_year": _int_or_none(row.get("latest_year")),
                "confidence": _int_or_none(row.get("confidence")) or 50,
                "source": (row.get("source") or "csv_import").strip(),
                "last_checked": _now(),
            }
            upsert_sponsor_history(conn, record)
            count += 1
    return count


# ---------------------------------------------------------------------------
# applications
# ---------------------------------------------------------------------------

def create_application(conn: sqlite3.Connection, job_id: int, mode: str) -> int:
    now = _now()
    cur = conn.execute(
        """INSERT INTO applications (job_id, mode, state, submitted, created_at, updated_at)
           VALUES (?, ?, 'DRAFT', 0, ?, ?)""",
        (job_id, mode, now, now),
    )
    conn.commit()
    return cur.lastrowid


def update_application(conn: sqlite3.Connection, application_id: int, fields: dict[str, Any]) -> None:
    if not fields:
        return
    fields = dict(fields)
    fields["updated_at"] = _now()
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(
        f"UPDATE applications SET {set_clause} WHERE id = ?",
        [*fields.values(), application_id],
    )
    conn.commit()


def get_application_for_job(conn: sqlite3.Connection, job_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM applications WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job_id,)
    ).fetchone()


def get_application(conn: sqlite3.Connection, application_id: int) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()


APPLICATION_STATUSES = (
    "SAVED", "PREPARING", "READY", "APPLIED", "PHONE_SCREEN", "INTERVIEW",
    "TECHNICAL_INTERVIEW", "OFFER", "REJECTED", "WITHDRAWN",
)


def list_applications(conn: sqlite3.Connection, status: Optional[str] = None) -> list[sqlite3.Row]:
    query = (
        "SELECT applications.*, jobs.company AS job_company, jobs.title AS job_title, "
        "jobs.location AS job_location, jobs.url AS job_url "
        "FROM applications JOIN jobs ON jobs.id = applications.job_id WHERE 1=1"
    )
    params: list[Any] = []
    if status:
        query += " AND applications.status = ?"
        params.append(status)
    query += " ORDER BY applications.updated_at DESC"
    return conn.execute(query, params).fetchall()
