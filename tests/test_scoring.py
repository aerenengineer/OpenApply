from app.matching.scoring import compute_match


def _entry_level_job(**overrides):
    job = {
        "title": "Embedded Systems Engineer",
        "company": "Example Robotics",
        "location": "Austin, TX",
        "description": (
            "Looking for an entry level embedded engineer with STM32, CAN bus and RTOS "
            "experience. We do provide visa sponsorship. 0-2 years experience."
        ),
        "requirements": "Bachelor's degree in Electrical Engineering preferred.",
        "sponsorship_status": "CONFIRMED",
        "remote_status": None,
    }
    job.update(overrides)
    return job


def test_strong_match_scores_high(base_profile):
    result = compute_match(_entry_level_job(), base_profile)
    assert result.score >= 70
    assert result.recommendation in ("APPLY", "CONSIDER")


def test_senior_high_experience_role_scores_very_low(base_profile):
    job = _entry_level_job(
        title="Principal Controls Engineer",
        description="Seeking a Principal Controls Engineer with 10+ years of experience leading teams.",
        sponsorship_status="UNKNOWN",
    )
    result = compute_match(job, base_profile)
    assert result.score < 40
    assert any("Principal" in r or "10+" in r for r in result.risks)


def test_no_matching_skills_lowers_score(base_profile):
    job = _entry_level_job(
        description="Looking for a mechanical engineer with SolidWorks and GD&T experience.",
    )
    result = compute_match(job, base_profile)
    low_skill_job_score = result.score

    strong_result = compute_match(_entry_level_job(), base_profile)
    assert low_skill_job_score < strong_result.score


def test_sponsorship_weight_affects_score(base_profile):
    confirmed = compute_match(_entry_level_job(sponsorship_status="CONFIRMED"), base_profile)
    no_sponsor = compute_match(_entry_level_job(sponsorship_status="NO"), base_profile)
    assert confirmed.score > no_sponsor.score


def test_score_bounded_between_0_and_100(base_profile):
    result = compute_match(_entry_level_job(), base_profile)
    assert 0 <= result.score <= 100
