-- OpenApply - SQLite schema

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_job_id TEXT,
    company TEXT NOT NULL,
    normalized_company TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT,
    country TEXT,
    salary_min REAL,
    salary_max REAL,
    currency TEXT,
    description TEXT,
    requirements TEXT,
    url TEXT NOT NULL,
    canonical_application_url TEXT,
    date_posted TEXT,
    date_found TEXT NOT NULL,

    sponsorship_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    sponsorship_confidence INTEGER NOT NULL DEFAULT 0,
    sponsorship_reasoning TEXT,

    citizenship_required INTEGER NOT NULL DEFAULT 0,
    clearance_required INTEGER NOT NULL DEFAULT 0,
    us_persons_only INTEGER NOT NULL DEFAULT 0,

    experience_min INTEGER,
    experience_max INTEGER,
    job_level TEXT DEFAULT 'UNKNOWN',
    remote_status TEXT,

    match_score INTEGER,
    match_reasoning TEXT,

    status TEXT NOT NULL DEFAULT 'NEW',
    rejection_reason TEXT,

    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,

    UNIQUE(url)
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_company ON jobs(normalized_company);
CREATE INDEX IF NOT EXISTS idx_jobs_match_score ON jobs(match_score);

CREATE TABLE IF NOT EXISTS sponsor_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    normalized_company_name TEXT NOT NULL UNIQUE,
    h1b_history INTEGER NOT NULL DEFAULT 0,
    number_of_petitions INTEGER,
    recent_petitions INTEGER,
    latest_year INTEGER,
    confidence INTEGER,
    source TEXT,
    last_checked TEXT
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    mode TEXT NOT NULL,
    resume_path TEXT,
    cover_letter_path TEXT,
    unknown_questions TEXT,
    filled_fields TEXT,
    state TEXT NOT NULL DEFAULT 'DRAFT',
    status TEXT NOT NULL DEFAULT 'SAVED',
    notes TEXT,
    submitted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_applications_job ON applications(job_id);
