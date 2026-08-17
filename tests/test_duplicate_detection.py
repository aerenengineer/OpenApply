from app.database import db


def test_exact_url_duplicate(conn):
    db.insert_job(conn, {
        "source": "greenhouse", "company": "Acme Robotics", "title": "Embedded Engineer",
        "location": "Austin, TX", "url": "https://example.com/job/1",
    })
    dup = db.find_duplicate_job(conn, "https://example.com/job/1", "Acme Robotics", "Embedded Engineer", "Austin, TX")
    assert dup is not None


def test_fuzzy_company_title_location_duplicate(conn):
    db.insert_job(conn, {
        "source": "greenhouse", "company": "Tesla, Inc.", "title": "Embedded Systems Engineer",
        "location": "Austin, TX", "url": "https://boards.greenhouse.io/tesla/1",
    })
    # Same job re-posted under a slightly different URL/company punctuation - should be caught.
    dup = db.find_duplicate_job(
        conn, "https://boards.greenhouse.io/tesla/1-reposted", "TESLA",
        "Embedded Systems Engineer", "Austin, TX",
    )
    assert dup is not None


def test_no_false_positive_for_different_job(conn):
    db.insert_job(conn, {
        "source": "greenhouse", "company": "Tesla, Inc.", "title": "Embedded Systems Engineer",
        "location": "Austin, TX", "url": "https://boards.greenhouse.io/tesla/1",
    })
    # Different role at the same company should NOT be flagged as a duplicate.
    dup = db.find_duplicate_job(
        conn, "https://boards.greenhouse.io/tesla/2", "Tesla, Inc.",
        "PCB Design Engineer", "Fremont, CA",
    )
    assert dup is None


def test_duplicate_not_inserted_twice_end_to_end(conn):
    job = {
        "source": "greenhouse", "company": "Acme Robotics", "title": "Firmware Engineer",
        "location": "Remote", "url": "https://example.com/job/42",
    }
    db.insert_job(conn, job)

    dup = db.find_duplicate_job(conn, job["url"], job["company"], job["title"], job["location"])
    if dup is None:
        db.insert_job(conn, job)

    count = conn.execute("SELECT COUNT(*) c FROM jobs").fetchone()["c"]
    assert count == 1
