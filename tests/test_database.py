from app.database import db


def test_insert_and_get_job(conn):
    job_id = db.insert_job(conn, {
        "source": "greenhouse", "company": "Acme Robotics", "title": "Embedded Engineer",
        "location": "Austin, TX", "url": "https://example.com/job/1",
        "description": "Embedded role.",
    })
    row = db.get_job(conn, job_id)
    assert row is not None
    assert row["company"] == "Acme Robotics"
    assert row["status"] == "NEW"
    assert row["normalized_company"] == "acme robotics"


def test_update_job(conn):
    job_id = db.insert_job(conn, {
        "source": "lever", "company": "Nimbus", "title": "Firmware Engineer",
        "url": "https://example.com/job/2",
    })
    db.update_job(conn, job_id, {"status": "REVIEWED", "match_score": 77})
    row = db.get_job(conn, job_id)
    assert row["status"] == "REVIEWED"
    assert row["match_score"] == 77
    assert row["updated_at"] is not None


def test_list_jobs_filters_by_status(conn):
    db.insert_job(conn, {"source": "lever", "company": "A", "title": "T1", "url": "https://x/1"})
    id2 = db.insert_job(conn, {"source": "lever", "company": "B", "title": "T2", "url": "https://x/2"})
    db.update_job(conn, id2, {"status": "SHORTLISTED", "match_score": 90})

    new_jobs = db.list_jobs(conn, status="NEW")
    shortlisted = db.list_jobs(conn, status="SHORTLISTED")
    assert len(new_jobs) == 1
    assert len(shortlisted) == 1
    assert shortlisted[0]["company"] == "B"


def test_sponsor_history_upsert_and_lookup(conn):
    db.upsert_sponsor_history(conn, {
        "company_name": "Tesla, Inc.", "h1b_history": 1, "number_of_petitions": 500,
        "recent_petitions": 120, "latest_year": 2024, "confidence": 80, "source": "test",
    })
    row = db.get_sponsor_history(conn, "TESLA")
    assert row is not None
    assert row["recent_petitions"] == 120

    # upsert again should update, not duplicate
    db.upsert_sponsor_history(conn, {
        "company_name": "Tesla Motors", "h1b_history": 1, "number_of_petitions": 600,
        "recent_petitions": 130, "latest_year": 2025, "confidence": 85, "source": "test2",
    })
    row2 = db.get_sponsor_history(conn, "Tesla")
    assert row2["recent_petitions"] == 130
    count = conn.execute("SELECT COUNT(*) c FROM sponsor_history").fetchone()["c"]
    assert count == 1


def test_import_h1b_csv(conn, tmp_path):
    csv_path = tmp_path / "h1b.csv"
    csv_path.write_text(
        "company_name,number_of_petitions,recent_petitions,latest_year,confidence,source\n"
        "Example Robotics Inc,50,10,2024,70,test_import\n",
        encoding="utf-8",
    )
    count = db.import_h1b_csv(conn, csv_path)
    assert count == 1
    row = db.get_sponsor_history(conn, "Example Robotics, Inc.")
    assert row is not None
    assert row["recent_petitions"] == 10


def test_applications_lifecycle(conn):
    job_id = db.insert_job(conn, {"source": "lever", "company": "A", "title": "T", "url": "https://x/9"})
    app_id = db.create_application(conn, job_id, "ASSISTED")
    row = db.get_application_for_job(conn, job_id)
    assert row["id"] == app_id
    assert row["state"] == "DRAFT"

    db.update_application(conn, app_id, {"state": "READY_FOR_USER_REVIEW", "submitted": 0})
    row2 = db.get_application_for_job(conn, job_id)
    assert row2["state"] == "READY_FOR_USER_REVIEW"
