"""Central path registry for OpenApply.

Every path that touches user-specific or generated data lives under
``user_data/`` by default (overridable with the ``OPENAPPLY_DATA_DIR``
environment variable, which is how tests and multi-profile setups can point
the whole app at an isolated directory without monkeypatching a dozen
modules individually).

Nothing under ``user_data/`` is ever committed to git - see the repo
``.gitignore``. Repo-shipped, non-personal data (built-in company catalog,
canonical question phrasing, *.example.json templates) stays under
``config/`` and ``data/`` and IS committed, because it contains no one's
personal information - it's the same for every user until they customize it.

Other modules should import the constants they need from here rather than
recomputing ``Path(__file__).resolve().parents[N]`` themselves - that
pattern is what made the personal-data migration this module exists for
error-prone in the first place.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]

# ---------------------------------------------------------------------------
# repo-shipped, non-personal (safe to commit)
# ---------------------------------------------------------------------------
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
PUBLIC_DATA_DIR = DATA_DIR / "public"

CANONICAL_QUESTIONS_PATH = CONFIG_DIR / "canonical_questions.json"
COMPANY_CATALOG_PATH = PUBLIC_DATA_DIR / "companies_catalog.json"
H1B_EXAMPLE_CSV_PATH = DATA_DIR / "h1b_employers.example.csv"

SETTINGS_EXAMPLE_PATH = CONFIG_DIR / "settings.example.json"
PROFILE_EXAMPLE_PATH = CONFIG_DIR / "profile.example.json"
ANSWERS_EXAMPLE_PATH = CONFIG_DIR / "answers.example.json"
MASTER_RESUME_EXAMPLE_PATH = ROOT_DIR / "resumes" / "master_resume.example.json"

# ---------------------------------------------------------------------------
# user-specific (never commit - see .gitignore)
# ---------------------------------------------------------------------------
USER_DATA_DIR = Path(os.environ.get("OPENAPPLY_DATA_DIR", str(ROOT_DIR / "user_data"))).resolve()

PROFILE_PATH = USER_DATA_DIR / "profile.json"
SETTINGS_PATH = USER_DATA_DIR / "settings.json"
ANSWERS_PATH = USER_DATA_DIR / "canonical_answers.json"
JOB_PREFERENCES_PATH = USER_DATA_DIR / "job_preferences.json"
CUSTOM_COMPANIES_PATH = USER_DATA_DIR / "custom_companies.json"
ONBOARDING_STATE_PATH = USER_DATA_DIR / "onboarding_state.json"

DB_PATH = USER_DATA_DIR / "applications.db"

RESUMES_DIR = USER_DATA_DIR / "resumes"
MASTER_RESUME_PATH = RESUMES_DIR / "master_resume.json"

GENERATED_DIR = USER_DATA_DIR / "generated"          # was outputs/applications
EXPORTS_DIR = USER_DATA_DIR / "exports"               # was reports/
UPLOADS_DIR = USER_DATA_DIR / "uploads"               # raw uploaded CV files

LOGS_DIR = USER_DATA_DIR / "logs"
ACTIONS_LOG_PATH = LOGS_DIR / "actions.log"
APP_LOG_PATH = LOGS_DIR / "app.log"
SCREENSHOTS_ERROR_DIR = LOGS_DIR / "screenshots" / "errors"

BROWSER_PROFILE_DIR = USER_DATA_DIR / "browser_profile"

H1B_USER_CSV_PATH = USER_DATA_DIR / "h1b_employers.csv"

ALL_USER_DATA_DIRS = (
    USER_DATA_DIR, RESUMES_DIR, GENERATED_DIR, EXPORTS_DIR, UPLOADS_DIR,
    LOGS_DIR, SCREENSHOTS_ERROR_DIR, BROWSER_PROFILE_DIR,
)


def ensure_user_data_dirs() -> None:
    """Create every user_data/ subdirectory. Safe to call repeatedly - never
    overwrites or deletes anything that already exists."""
    for directory in ALL_USER_DATA_DIRS:
        directory.mkdir(parents=True, exist_ok=True)
