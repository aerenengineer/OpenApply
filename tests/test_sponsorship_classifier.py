from app.sponsorship.classifier import analyze_sponsorship


def test_confirmed_positive_statement(settings):
    result = analyze_sponsorship("We do provide visa sponsorship for this role.", settings=settings)
    assert result.status == "CONFIRMED"
    assert result.confidence >= 80


def test_likely_from_weak_positive_terms(settings):
    result = analyze_sponsorship(
        "Open to OPT/STEM OPT candidates and new grads. No explicit sponsorship statement.",
        settings=settings,
    )
    assert result.status == "LIKELY"


def test_unknown_when_no_signal(settings):
    result = analyze_sponsorship("Great team, great snacks, apply now.", settings=settings)
    assert result.status == "UNKNOWN"
    assert result.confidence < 40


def test_history_upgrades_unknown_to_likely(settings, conn):
    from app.database import db

    db.upsert_sponsor_history(conn, {
        "company_name": "Acme Robotics", "h1b_history": 1, "number_of_petitions": 40,
        "recent_petitions": 12, "latest_year": 2024, "confidence": 65, "source": "test",
    })
    history_row = db.get_sponsor_history(conn, "Acme Robotics")

    result = analyze_sponsorship(
        "Join our robotics team building next-gen manipulators.",
        sponsor_history_row=history_row, settings=settings,
    )
    assert result.status == "LIKELY"
    assert "history" in result.reasoning.lower() or "history" in result.sources["employer_sponsorship_history"].lower()


def test_eu_citizenship_required_is_detected(settings):
    result = analyze_sponsorship(
        "Applicants must be an EU citizen to be considered for this role.",
        settings=settings,
    )
    assert result.eu_citizenship_required is True
    assert result.status == "NO"


def test_eu_citizenship_not_flagged_when_not_mentioned(settings):
    result = analyze_sponsorship("We build robots. Apply now.", settings=settings)
    assert result.eu_citizenship_required is False


def test_history_does_not_override_explicit_no(settings, conn):
    from app.database import db

    db.upsert_sponsor_history(conn, {
        "company_name": "Acme Robotics", "h1b_history": 1, "number_of_petitions": 40,
        "recent_petitions": 12, "latest_year": 2024, "confidence": 65, "source": "test",
    })
    history_row = db.get_sponsor_history(conn, "Acme Robotics")

    result = analyze_sponsorship(
        "This role does not sponsor employment visas.",
        sponsor_history_row=history_row, settings=settings,
    )
    assert result.status == "NO"
