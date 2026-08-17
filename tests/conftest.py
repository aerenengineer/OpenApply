import json
from pathlib import Path

import pytest

from app.database import db

ROOT_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def conn(tmp_path):
    connection = db.get_connection(tmp_path / "test.db")
    db.init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def settings():
    with open(ROOT_DIR / "config" / "settings.example.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def base_profile():
    return {
        "first_name": "Test", "last_name": "User", "email": "test@example.com",
        "phone": "555-0000", "country": "Turkey", "city": "Istanbul",
        "linkedin": "", "github": "", "portfolio": "",
        "require_sponsorship": True, "authorized_to_work_in_us": False,
        "us_citizen": False, "authorized_to_work_in_eu": False, "eu_citizen": False,
        "willing_to_relocate": True,
        "education": [{"degree": "BS", "field_of_study": "Electrical Engineering",
                        "school": "Test University", "start_year": 2019, "end_year": 2023}],
        "experience": [{"company": "Test Co", "title": "Intern", "location": "Remote",
                         "start_date": "2022", "end_date": "2023",
                         "bullets": ["Worked on embedded firmware."], "technologies": ["STM32"]}],
        "skills": ["C", "C++", "STM32", "CAN bus", "RTOS"],
        "projects": [],
        "preferred_roles": ["Embedded Systems Engineer"],
        "preferred_locations": [],
        "minimum_salary": None,
    }


@pytest.fixture
def isolated_user_data(tmp_path, monkeypatch):
    """Redirects every user_data/-derived path constant the web app and CLI
    use to a fresh tmp_path, so web/integration tests never touch the real
    user_data/ on disk. Each affected module imported its own path constant
    at import time (`from app.utils.paths import X`), so each binding has to
    be monkeypatched individually rather than just the env var."""
    root = tmp_path / "user_data"
    root.mkdir()
    (root / "resumes").mkdir()
    (root / "generated").mkdir()
    (root / "uploads").mkdir()
    (root / "logs" / "screenshots" / "errors").mkdir(parents=True)

    from app import config as config_module
    from app.application_engine import application_state
    from app.database import db as db_module
    from app.resumes import resume_builder
    from app.sponsorship import h1b_history
    from app.utils import logger as logger_module
    from app.utils import paths as paths_module
    from app.utils import uploads as uploads_module
    from app.web.routes import onboarding as onboarding_routes
    from app.web.routes import resume as resume_routes
    from app.web.routes import sponsorship as sponsorship_routes

    monkeypatch.setattr(paths_module, "USER_DATA_DIR", root)
    monkeypatch.setattr(config_module, "PROFILE_PATH", root / "profile.json")
    monkeypatch.setattr(config_module, "SETTINGS_PATH", root / "settings.json")
    monkeypatch.setattr(config_module, "ANSWERS_PATH", root / "canonical_answers.json")
    monkeypatch.setattr(config_module, "JOB_PREFERENCES_PATH", root / "job_preferences.json")
    monkeypatch.setattr(config_module, "CUSTOM_COMPANIES_PATH", root / "custom_companies.json")
    monkeypatch.setattr(db_module, "DB_PATH", root / "applications.db")
    monkeypatch.setattr(resume_builder, "MASTER_RESUME_PATH", root / "resumes" / "master_resume.json")
    monkeypatch.setattr(resume_builder, "PROFILE_PATH", root / "profile.json")
    monkeypatch.setattr(resume_builder, "OUTPUTS_DIR", root / "generated")
    monkeypatch.setattr(resume_routes, "MASTER_RESUME_PATH", root / "resumes" / "master_resume.json")
    monkeypatch.setattr(resume_routes, "GENERATED_DIR", root / "generated")
    monkeypatch.setattr(uploads_module, "UPLOADS_DIR", root / "uploads")
    monkeypatch.setattr(onboarding_routes, "ONBOARDING_STATE_PATH", root / "onboarding_state.json")
    monkeypatch.setattr(logger_module, "LOG_DIR", root / "logs")
    monkeypatch.setattr(logger_module, "ACTIONS_LOG", root / "logs" / "actions.log")
    monkeypatch.setattr(logger_module, "APP_LOG", root / "logs" / "app.log")
    monkeypatch.setattr(logger_module, "_logger", None)
    monkeypatch.setattr(application_state, "SCREENSHOTS_ERROR_DIR", root / "logs" / "screenshots" / "errors")
    monkeypatch.setattr(h1b_history, "DEFAULT_CSV_PATH", root / "h1b_employers.csv")
    monkeypatch.setattr(sponsorship_routes, "H1B_USER_CSV_PATH", root / "h1b_employers.csv")

    return root


@pytest.fixture
def web_client(isolated_user_data):
    from fastapi.testclient import TestClient

    from app.web.server import create_app

    return TestClient(create_app())
