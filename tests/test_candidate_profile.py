from app.candidate_profile import LOCKED_FACT_FIELDS, CandidateProfile


def test_locked_facts_default_to_none_not_false():
    profile = CandidateProfile()
    for field in LOCKED_FACT_FIELDS:
        assert getattr(profile, field) is None


def test_missing_locked_facts_reports_unanswered_fields():
    profile = CandidateProfile(us_citizen=True, authorized_to_work_in_us=True)
    missing = profile.missing_locked_facts()
    assert "us_citizen" not in missing
    assert "authorized_to_work_in_us" not in missing
    assert "require_sponsorship" in missing
    assert not profile.is_locked_facts_complete()


def test_is_locked_facts_complete_once_all_answered_even_if_false():
    data = {f: False for f in LOCKED_FACT_FIELDS}
    profile = CandidateProfile(**data)
    assert profile.is_locked_facts_complete()


def test_round_trip_preserves_unknown_extra_fields():
    raw = {
        "first_name": "Jordan", "last_name": "Rivera", "email": "jordan.rivera@example.com",
        "some_future_field_not_yet_in_schema": "kept",
    }
    profile = CandidateProfile.from_profile_dict(raw)
    out = profile.to_profile_dict()
    assert out["first_name"] == "Jordan"
    assert out["some_future_field_not_yet_in_schema"] == "kept"


def test_education_experience_projects_default_to_empty_lists():
    profile = CandidateProfile()
    assert profile.education == []
    assert profile.experience == []
    assert profile.projects == []
