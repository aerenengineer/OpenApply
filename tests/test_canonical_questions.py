from app.application_engine.screening import load_canonical_questions, match_question


def test_known_variant_resolves_to_canonical_key():
    canonical = load_canonical_questions()
    key, info = match_question(
        "Do you require employment visa sponsorship?", canonical,
    )
    assert key == "require_sponsorship"
    assert info.get("locked") is True


def test_differently_phrased_variant_same_canonical_key():
    canonical = load_canonical_questions()
    key1, _ = match_question("Will you now or in the future require sponsorship for employment visa status?", canonical)
    key2, _ = match_question("Do you now or will you in the future require sponsorship for an employment visa?", canonical)
    assert key1 == key2 == "require_sponsorship"


def test_us_citizen_variant_matches():
    canonical = load_canonical_questions()
    key, info = match_question("Are you a US citizen?", canonical)
    assert key == "us_citizen"
    assert info.get("locked") is True


def test_unrelated_question_does_not_match():
    canonical = load_canonical_questions()
    key, info = match_question("What is your favorite color?", canonical)
    assert key is None
    assert info == {}


def test_contextual_question_flagged_as_contextual_not_locked():
    canonical = load_canonical_questions()
    key, info = match_question("Why do you want to work here?", canonical)
    assert key == "why_this_company"
    assert info.get("contextual") is True
    assert not info.get("locked")
