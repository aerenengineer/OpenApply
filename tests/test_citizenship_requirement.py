from app.matching.rejection import evaluate_hard_rejection


def _profile(**overrides):
    base = {
        "us_citizen": False, "require_sponsorship": True, "authorized_to_work_in_us": False,
        "eu_citizen": False, "authorized_to_work_in_eu": False,
    }
    base.update(overrides)
    return base


def test_citizenship_required_rejects_non_citizen():
    reason = evaluate_hard_rejection(
        _profile(us_citizen=False), sponsorship_status="UNKNOWN",
        citizenship_required=True, clearance_required=False,
    )
    assert reason is not None
    assert "citizen" in reason.lower()


def test_citizenship_required_does_not_reject_actual_citizen():
    reason = evaluate_hard_rejection(
        _profile(us_citizen=True), sponsorship_status="UNKNOWN",
        citizenship_required=True, clearance_required=False,
    )
    assert reason is None


def test_eu_citizenship_required_rejects_non_eu_citizen():
    reason = evaluate_hard_rejection(
        _profile(eu_citizen=False), sponsorship_status="UNKNOWN",
        citizenship_required=False, clearance_required=False, eu_citizenship_required=True,
    )
    assert reason is not None
    assert "eu" in reason.lower()


def test_eu_citizenship_required_does_not_reject_actual_eu_citizen():
    reason = evaluate_hard_rejection(
        _profile(eu_citizen=True), sponsorship_status="UNKNOWN",
        citizenship_required=False, clearance_required=False, eu_citizenship_required=True,
    )
    assert reason is None


def test_clearance_required_rejects_regardless_of_citizenship():
    reason = evaluate_hard_rejection(
        _profile(us_citizen=False), sponsorship_status="UNKNOWN",
        citizenship_required=False, clearance_required=True,
    )
    assert reason is not None
    assert "clearance" in reason.lower()


def test_no_sponsorship_rejects_when_profile_requires_it():
    reason = evaluate_hard_rejection(
        _profile(require_sponsorship=True), sponsorship_status="NO",
        citizenship_required=False, clearance_required=False,
    )
    assert reason is not None


def test_no_sponsorship_does_not_reject_when_profile_does_not_need_it():
    reason = evaluate_hard_rejection(
        _profile(require_sponsorship=False), sponsorship_status="NO",
        citizenship_required=False, clearance_required=False,
    )
    assert reason is None


def test_clean_job_passes_through():
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False,
    )
    assert reason is None


def test_us_persons_only_rejects_when_no_existing_authorization():
    reason = evaluate_hard_rejection(
        _profile(us_citizen=False), sponsorship_status="UNKNOWN",
        citizenship_required=False, clearance_required=False, us_persons_only=True,
    )
    assert reason is not None


def test_other_location_is_rejected_with_default_target_regions():
    """Default target_regions is ("US",) - a confidently-OTHER location is
    out of scope."""
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False, country_status="OTHER",
    )
    assert reason is not None
    assert "united states" in reason.lower()


def test_unknown_location_is_not_rejected():
    """A job whose location we couldn't confidently classify must NOT be
    rejected - only a confident out-of-scope classification does."""
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False, country_status="UNKNOWN",
    )
    assert reason is None


def test_us_location_is_not_rejected():
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False, country_status="US",
    )
    assert reason is None


def test_eu_location_is_rejected_when_only_us_is_targeted():
    """With the default single-region target, an EU posting is out of
    scope just like any other non-target region."""
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False, country_status="EU",
    )
    assert reason is not None


def test_eu_location_is_not_rejected_when_eu_is_a_target_region():
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False,
        country_status="EU", target_regions=["US", "EU"],
    )
    assert reason is None


def test_us_location_is_not_rejected_when_target_regions_includes_both():
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False,
        country_status="US", target_regions=["US", "EU"],
    )
    assert reason is None


def test_other_location_is_rejected_even_when_both_regions_targeted():
    reason = evaluate_hard_rejection(
        _profile(), sponsorship_status="LIKELY",
        citizenship_required=False, clearance_required=False,
        country_status="OTHER", target_regions=["US", "EU"],
    )
    assert reason is not None
    assert "united states" in reason.lower() and "eu" in reason.lower()
