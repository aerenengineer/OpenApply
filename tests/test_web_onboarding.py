"""End-to-end onboarding flow through the FastAPI web app: upload -> review
-> work authorization (locked facts) -> preferences -> dashboard. Uses a
synthetic fixture person (tests/fixtures/fake_resume.txt) - never real data.
"""
from __future__ import annotations

import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_root_and_dashboard_redirect_to_onboarding_when_no_profile(web_client):
    r = web_client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/onboarding"

    r = web_client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/onboarding"


def test_full_onboarding_flow(web_client, isolated_user_data):
    resume_path = FIXTURES_DIR / "fake_resume.txt"
    with open(resume_path, "rb") as f:
        r = web_client.post(
            "/onboarding/upload",
            files={"resume": ("fake_resume.txt", f, "text/plain")},
            follow_redirects=False,
        )
    assert r.status_code == 303
    assert r.headers["location"] == "/onboarding/review"

    r = web_client.get("/onboarding/review")
    assert r.status_code == 200
    assert "jordan.rivera@example.com" in r.text
    assert "Jordan" in r.text

    r = web_client.post(
        "/onboarding/review",
        data={
            "first_name": "Jordan", "last_name": "Rivera", "email": "jordan.rivera@example.com",
            "phone": "415-555-0134", "country": "USA", "city": "Remote",
            "linkedin": "linkedin.com/in/jordanrivera", "github": "github.com/jordanrivera",
            "portfolio": "jordanrivera.dev", "headline": "Backend Engineer",
            "skills": "Python, Go, PostgreSQL, Kubernetes",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/onboarding/work-authorization"

    r = web_client.post(
        "/onboarding/work-authorization",
        data={
            "willing_to_relocate": "yes", "us_citizen": "yes", "authorized_to_work_in_us": "yes",
            "require_sponsorship": "no",
            # EU fields deliberately omitted/left "unknown" - must never default to a guess
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/onboarding/preferences"

    r = web_client.post(
        "/onboarding/preferences",
        data={
            "target_roles": "Backend Engineer, Platform Engineer",
            "target_regions": ["US"],
            "preferred_locations": "Remote",
            "minimum_salary": "120000",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/dashboard?onboarded=1"

    profile_path = isolated_user_data / "profile.json"
    assert profile_path.exists()
    profile = json.loads(profile_path.read_text(encoding="utf-8"))

    assert profile["email"] == "jordan.rivera@example.com"
    assert profile["us_citizen"] is True
    assert profile["require_sponsorship"] is False
    # Never guessed - EU questions were left unanswered.
    assert profile["eu_citizen"] is None
    assert profile["authorized_to_work_in_eu"] is None
    assert profile["minimum_salary"] == 120000.0

    # Onboarding gate is now open.
    r = web_client.get("/dashboard")
    assert r.status_code == 200


def test_skip_upload_starts_from_blank_profile(web_client):
    r = web_client.get("/onboarding/skip-upload", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/onboarding/review"

    r = web_client.get("/onboarding/review")
    assert r.status_code == 200
