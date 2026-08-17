from app.database import db
from app.database import migrations


def test_fresh_db_has_notes_and_status_columns(conn):
    columns = {row[1] for row in conn.execute("PRAGMA table_info(applications)").fetchall()}
    assert "notes" in columns
    assert "status" in columns


def test_migrations_recorded_and_idempotent(conn):
    # init_db (used by the `conn` fixture) already ran migrations once -
    # running again must be a safe no-op.
    applied_again = migrations.run_migrations(conn)
    assert applied_again == []
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    assert len(rows) == len(migrations.MIGRATIONS)


def test_migration_on_pre_existing_db_without_new_columns_adds_them_without_data_loss(tmp_path):
    """Simulates a real user's database created before notes/status
    existed: a DB with the applications table but missing those columns,
    already containing a row - migrating must not lose that row."""
    import sqlite3

    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    # jobs/sponsor_history columns are unchanged since day one - only
    # applications.notes/status are new in this release, so the "legacy"
    # applications table below is exactly the pre-0.1.0 shape (everything
    # from schema.sql except notes/status).
    conn.execute("""CREATE TABLE jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, source_job_id TEXT,
        company TEXT NOT NULL, normalized_company TEXT NOT NULL, title TEXT NOT NULL,
        location TEXT, country TEXT, salary_min REAL, salary_max REAL, currency TEXT,
        description TEXT, requirements TEXT, url TEXT NOT NULL UNIQUE,
        canonical_application_url TEXT, date_posted TEXT, date_found TEXT NOT NULL,
        sponsorship_status TEXT NOT NULL DEFAULT 'UNKNOWN', sponsorship_confidence INTEGER NOT NULL DEFAULT 0,
        sponsorship_reasoning TEXT, citizenship_required INTEGER NOT NULL DEFAULT 0,
        clearance_required INTEGER NOT NULL DEFAULT 0, us_persons_only INTEGER NOT NULL DEFAULT 0,
        experience_min INTEGER, experience_max INTEGER, job_level TEXT DEFAULT 'UNKNOWN',
        remote_status TEXT, match_score INTEGER, match_reasoning TEXT,
        status TEXT NOT NULL DEFAULT 'NEW', rejection_reason TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        mode TEXT NOT NULL, resume_path TEXT, cover_letter_path TEXT,
        unknown_questions TEXT, filled_fields TEXT, state TEXT NOT NULL DEFAULT 'DRAFT',
        submitted INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )""")
    conn.execute(
        "INSERT INTO jobs (source, company, normalized_company, title, url, date_found, created_at, updated_at) "
        "VALUES ('lever', 'Acme', 'acme', 'Engineer', 'https://x/1', 'now', 'now', 'now')"
    )
    conn.execute("INSERT INTO applications (job_id, mode, created_at, updated_at) VALUES (1, 'ASSISTED', 'now', 'now')")
    conn.commit()
    conn.close()

    conn2 = db.get_connection(path)
    db.init_db(conn2)  # applies schema.sql (IF NOT EXISTS - no-op on existing tables) + migrations

    columns = {row[1] for row in conn2.execute("PRAGMA table_info(applications)").fetchall()}
    assert "notes" in columns
    assert "status" in columns

    row = conn2.execute("SELECT * FROM applications WHERE id = 1").fetchone()
    assert row is not None
    assert row["mode"] == "ASSISTED"  # original data preserved
    assert row["status"] == "SAVED"  # new column got its default, not NULL/lost
    conn2.close()
