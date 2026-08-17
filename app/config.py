"""Shared config I/O for both the CLI (main.py) and the web app.

Centralizes reading/writing the small set of user_data/*.json files so
there's exactly one place that knows the fallback rules (e.g. "no
user_data/settings.json yet -> use the repo's generic example defaults"),
instead of every caller reimplementing it slightly differently.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from app.utils.paths import (
    ANSWERS_PATH,
    CUSTOM_COMPANIES_PATH,
    JOB_PREFERENCES_PATH,
    PROFILE_PATH,
    SETTINGS_EXAMPLE_PATH,
    SETTINGS_PATH,
    ensure_user_data_dirs,
)


def _read_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_settings() -> dict:
    """user_data/settings.json if the user has one yet, else the repo's
    generic config/settings.example.json defaults - never written to disk
    until the user actually saves settings from the web UI."""
    if SETTINGS_PATH.exists():
        return _read_json(SETTINGS_PATH)
    if SETTINGS_EXAMPLE_PATH.exists():
        return _read_json(SETTINGS_EXAMPLE_PATH)
    return {}


def save_settings(settings: dict) -> None:
    ensure_user_data_dirs()
    _write_json(SETTINGS_PATH, settings)


def is_onboarded() -> bool:
    return PROFILE_PATH.exists()


def load_profile(required: bool = False) -> Optional[dict]:
    if not PROFILE_PATH.exists():
        if required:
            raise FileNotFoundError(
                "user_data/profile.json not found. Complete onboarding in the web app "
                "(upload a resume, or fill out your profile by hand) first."
            )
        return None
    return _read_json(PROFILE_PATH)


def save_profile(profile: dict) -> None:
    ensure_user_data_dirs()
    _write_json(PROFILE_PATH, profile)


def load_answers() -> dict:
    if not ANSWERS_PATH.exists():
        return {}
    return _read_json(ANSWERS_PATH)


def save_answers(answers: dict) -> None:
    ensure_user_data_dirs()
    _write_json(ANSWERS_PATH, answers)


def load_job_preferences() -> dict:
    if not JOB_PREFERENCES_PATH.exists():
        return {}
    return _read_json(JOB_PREFERENCES_PATH)


def save_job_preferences(prefs: dict) -> None:
    ensure_user_data_dirs()
    _write_json(JOB_PREFERENCES_PATH, prefs)


def load_custom_companies() -> dict:
    if not CUSTOM_COMPANIES_PATH.exists():
        return {"companies": [], "company_careers": []}
    return _read_json(CUSTOM_COMPANIES_PATH)


def save_custom_companies(data: dict) -> None:
    ensure_user_data_dirs()
    _write_json(CUSTOM_COMPANIES_PATH, data)
