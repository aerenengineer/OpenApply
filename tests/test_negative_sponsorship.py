from app.sponsorship.classifier import analyze_sponsorship


def test_explicit_no_sponsorship(settings):
    result = analyze_sponsorship("Unfortunately, there is no sponsorship available for this position.", settings=settings)
    assert result.status == "NO"
    assert result.confidence >= 80


def test_will_not_sponsor(settings):
    result = analyze_sponsorship("We will not sponsor now or in the future.", settings=settings)
    assert result.status == "NO"


def test_must_be_authorized_without_sponsorship(settings):
    result = analyze_sponsorship(
        "Applicants must be authorized to work without sponsorship.", settings=settings,
    )
    assert result.status == "NO"


def test_negated_positive_phrase_reads_negative(settings):
    """'unable to sponsor' contains the substring 'able to sponsor' (a positive
    phrase) - the classifier must not be fooled by that and must not report
    a positive match here."""
    result = analyze_sponsorship("We are unable to sponsor visas at this time.", settings=settings)
    assert result.status == "NO"
    assert result.confidence >= 80


def test_positive_phrase_not_falsely_flagged_negative(settings):
    """The literal spec example: 'We do provide visa sponsorship' must read positive,
    even though a naive 'contains no/not' scan might get confused nearby."""
    result = analyze_sponsorship("We do provide visa sponsorship.", settings=settings)
    assert result.status == "CONFIRMED"


def test_us_citizenship_required_sets_flag(settings):
    result = analyze_sponsorship("U.S. Citizenship required for this role.", settings=settings)
    assert result.status == "NO"
    assert result.citizenship_required is True


def test_active_clearance_required_sets_flag(settings):
    result = analyze_sponsorship("This position requires an active security clearance.", settings=settings)
    assert result.clearance_required is True
    assert result.status == "NO"


def test_itar_mention_alone_does_not_set_citizenship_flag(settings):
    """Merely mentioning export-control terms (ITAR/EAR) must NOT be treated
    as an automatic citizenship/clearance requirement - only an explicit
    eligibility statement should."""
    result = analyze_sponsorship(
        "This role may involve access to ITAR-controlled technical data.", settings=settings,
    )
    assert result.citizenship_required is False
    assert result.clearance_required is False


def test_contradictory_language_is_unlikely_not_confirmed(settings):
    result = analyze_sponsorship(
        "We do provide visa sponsorship for most roles, however this position will not sponsor now or in the future.",
        settings=settings,
    )
    assert result.status == "UNLIKELY"
