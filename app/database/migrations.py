"""Lightweight versioned SQLite migrations.

``schema.sql`` (applied via ``executescript`` in ``db.init_db``) is
idempotent (`CREATE TABLE IF NOT EXISTS`) and stays the source of truth for
brand-new databases. This module handles the narrower case that matters for
an already-populated database belonging to a real user upgrading between
OpenApply versions: adding new columns/tables without ever dropping or
rewriting existing rows.

Each migration is a ``(version, description, sql_statements)`` tuple. A
``schema_migrations`` table tracks which versions have already been
applied, so re-running ``init_db`` against an existing database is always
safe and a no-op past the first time.
"""
from __future__ import annotations

import sqlite3

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        "Add applications.notes for the application tracker's free-text notes field",
        ["ALTER TABLE applications ADD COLUMN notes TEXT"],
    ),
    (
        2,
        "Add applications.status for the user-managed pipeline status "
        "(SAVED/PREPARING/READY/APPLIED/PHONE_SCREEN/INTERVIEW/"
        "TECHNICAL_INTERVIEW/OFFER/REJECTED/WITHDRAWN), distinct from the "
        "internal automation `state` column",
        ["ALTER TABLE applications ADD COLUMN status TEXT NOT NULL DEFAULT 'SAVED'"],
    ),
]


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version INTEGER PRIMARY KEY, description TEXT, applied_at TEXT NOT NULL DEFAULT (datetime('now'))"
        ")"
    )
    conn.commit()


def _applied_versions(conn: sqlite3.Connection) -> set[int]:
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    return {row[0] for row in rows}


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(row[1] == column for row in rows)


def run_migrations(conn: sqlite3.Connection) -> list[int]:
    """Apply any migrations not yet recorded as applied. Returns the list of
    newly-applied version numbers (empty if the database was already
    current). Never destructive - only ADD COLUMN / CREATE TABLE IF NOT
    EXISTS style statements belong in MIGRATIONS."""
    _ensure_migrations_table(conn)
    applied = _applied_versions(conn)
    newly_applied = []

    for version, description, statements in MIGRATIONS:
        if version in applied:
            continue
        for statement in statements:
            try:
                conn.execute(statement)
            except sqlite3.OperationalError as exc:
                # "duplicate column" etc. - the column/table already exists
                # (e.g. a fresh DB created straight from the current
                # schema.sql already has it). Safe to treat as already-applied.
                if "duplicate column" not in str(exc).lower() and "already exists" not in str(exc).lower():
                    raise
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, description) VALUES (?, ?)",
            (version, description),
        )
        newly_applied.append(version)

    conn.commit()
    return newly_applied
