from app.application_engine.screening import resolve_answer


LOCKED_INFO = {"locked": True}
DEMOGRAPHIC_INFO = {"locked": True, "demographic": True}
CONTEXTUAL_INFO = {"locked": False, "contextual": True}
PLAIN_INFO = {"locked": False}


def test_require_sponsorship_comes_from_profile_verbatim(base_profile):
    resolution, value = resolve_answer("require_sponsorship", LOCKED_INFO, base_profile, {})
    assert resolution == "LOCKED_FROM_PROFILE"
    assert value == base_profile["require_sponsorship"]


def test_us_citizen_comes_from_profile_verbatim(base_profile):
    resolution, value = resolve_answer("us_citizen", LOCKED_INFO, base_profile, {})
    assert resolution == "LOCKED_FROM_PROFILE"
    assert value is base_profile["us_citizen"]


def test_willing_to_relocate_comes_from_profile_verbatim(base_profile):
    resolution, value = resolve_answer("willing_to_relocate", LOCKED_INFO, base_profile, {})
    assert resolution == "LOCKED_FROM_PROFILE"
    assert value is base_profile["willing_to_relocate"]


def test_locked_field_never_falls_back_to_ai_guess(base_profile):
    """A locked canonical key with no profile mapping and no answers.json entry
    must resolve to UNKNOWN_QUESTION - never a guessed value."""
    resolution, value = resolve_answer("some_new_locked_question", LOCKED_INFO, base_profile, {})
    assert resolution == "UNKNOWN_QUESTION"
    assert value is None


def test_demographic_without_configured_answer_requires_user_action(base_profile):
    resolution, value = resolve_answer("gender", DEMOGRAPHIC_INFO, base_profile, {})
    assert resolution == "USER_ACTION_REQUIRED"
    assert value is None


def test_demographic_with_configured_answer_is_used(base_profile):
    answers = {"eeo": {"gender": "Decline to self-identify"}}
    resolution, value = resolve_answer("gender", DEMOGRAPHIC_INFO, base_profile, answers)
    assert resolution == "LOCKED_FROM_ANSWERS"
    assert value == "Decline to self-identify"


def test_contextual_question_is_not_auto_filled_here(base_profile):
    """Contextual questions are handed back to the caller (cover letter /
    resume content) - resolve_answer itself never fabricates the value."""
    resolution, value = resolve_answer("why_this_company", CONTEXTUAL_INFO, base_profile, {})
    assert resolution == "CONTEXTUAL"
    assert value is None


def test_plain_known_question_from_answers_json(base_profile):
    answers = {"how_did_you_hear": "Company careers page"}
    resolution, value = resolve_answer("how_did_you_hear", PLAIN_INFO, base_profile, answers)
    assert resolution == "LOCKED_FROM_ANSWERS"
    assert value == "Company careers page"


def test_plain_unknown_question_is_unknown(base_profile):
    resolution, value = resolve_answer("salary_expectation", PLAIN_INFO, base_profile, {})
    assert resolution == "UNKNOWN_QUESTION"
    assert value is None
