"""Smoke tests for every main sidebar page once a profile exists, plus the
job -> prepare application -> tracker flow and path-traversal protection on
file downloads."""
from __future__ import annotations

import json

from app.database import db

PAGES = [
    "/dashboard", "/jobs", "/discover", "/applications", "/resume",
    "/profile", "/answers", "/sponsorship", "/settings", "/logs", "/about", "/health",
]


def _onboard(user_data_dir):
    profile = {
        "first_name": "Jordan", "last_name": "Rivera", "email": "jordan.rivera@example.com",
        "phone": "415-555-0134", "country": "USA", "city": "Remote",
        "linkedin": "", "github": "", "portfolio": "", "headline": "Backend Engineer",
        "us_citizen": True, "authorized_to_work_in_us": True, "require_sponsorship": False,
        "eu_citizen": None, "authorized_to_work_in_eu": None, "willing_to_relocate": True,
        "education": [], "experience": [], "projects": [],
        "skills": ["Python", "Go"], "preferred_roles": ["Backend Engineer"],
        "preferred_locations": [], "minimum_salary": None,
    }
    (user_data_dir / "profile.json").write_text(json.dumps(profile), encoding="utf-8")
    return profile


def test_all_main_pages_render_once_onboarded(web_client, isolated_user_data):
    _onboard(isolated_user_data)
    for page in PAGES:
        r = web_client.get(page)
        assert r.status_code == 200, f"{page} returned {r.status_code}: {r.text[:500]}"


def test_job_prepare_application_and_tracker_flow(web_client, isolated_user_data):
    _onboard(isolated_user_data)

    conn = db.get_connection(isolated_user_data / "applications.db")
    db.init_db(conn)
    job_id = db.insert_job(conn, {
        "source": "greenhouse", "company": "Acme Robotics", "title": "Backend Engineer",
        "location": "Remote", "url": "https://example.com/job/1",
        "description": "Python and Go backend role.", "requirements": "",
    })
    conn.close()

    r = web_client.get(f"/jobs/{job_id}")
    assert r.status_code == 200
    assert "Backend Engineer" in r.text

    r = web_client.post(f"/jobs/{job_id}/prepare", follow_redirects=False)
    assert r.status_code == 303
    application_url = r.headers["location"]
    assert application_url.startswith("/applications/")

    r = web_client.get(application_url)
    assert r.status_code == 200

    application_id = application_url.rsplit("/", 1)[-1]
    r = web_client.post(f"/applications/{application_id}/status", data={"status": "APPLIED"}, follow_redirects=False)
    assert r.status_code == 303

    r = web_client.post(f"/applications/{application_id}/notes", data={"notes": "Followed up via email"}, follow_redirects=False)
    assert r.status_code == 303

    r = web_client.get(application_url)
    assert "Followed up via email" in r.text

    # The job's own status flips to APPLIED once the application does.
    conn = db.get_connection(isolated_user_data / "applications.db")
    row = db.get_job(conn, job_id)
    conn.close()
    assert row["status"] == "APPLIED"


def test_download_resume_path_traversal_is_blocked(web_client, isolated_user_data):
    _onboard(isolated_user_data)
    r = web_client.get("/resume/download/foo/bar/../../../etc/passwd", follow_redirects=False)
    assert r.status_code == 404

    r = web_client.get("/resume/download/master.exe", follow_redirects=False)
    assert r.status_code == 400
