from app.utils.geography import classify_location_country


def test_us_state_abbreviation_after_comma():
    assert classify_location_country("San Jose, CA") == "US"
    assert classify_location_country("Austin, TX") == "US"
    assert classify_location_country("New York, NY") == "US"


def test_us_full_state_name():
    assert classify_location_country("Mountain View, California (HQ)") == "US"


def test_explicit_united_states_marker():
    assert classify_location_country("Remote - United States") == "US"


def test_bare_us_token_marker():
    """Bare 'US' as its own token (not part of a longer word) is a common
    ATS shorthand, e.g. 'Remote - US' or 'Remote, US'."""
    assert classify_location_country("Remote - US") == "US"
    assert classify_location_country("Remote, US") == "US"
    assert classify_location_country("Austin, Texas") != "OTHER"  # sanity: not a false 'us' match inside another word


def test_eu_country_name():
    assert classify_location_country("Berlin, Germany") == "EU"
    assert classify_location_country("Grenoble, France") == "EU"
    assert classify_location_country("Cork, Ireland") == "EU"


def test_eu_city_hint_without_country_name():
    assert classify_location_country("Budapest") == "EU"
    assert classify_location_country("Espoo") == "EU"


def test_eu_city_hint_survives_diacritics():
    assert classify_location_country("Göttingen, Germany") == "EU"


def test_eu_trailing_country_code():
    assert classify_location_country("Munich, DE") == "EU"


def test_non_eu_european_country_is_other_not_eu():
    """UK/Switzerland/Norway/Turkey are Europe but not EU member states."""
    assert classify_location_country("London, United Kingdom") == "OTHER"
    assert classify_location_country("Zurich, Switzerland") == "OTHER"
    assert classify_location_country("Sakarya, Turkey") == "OTHER"


def test_other_country_name():
    assert classify_location_country("Bengaluru, India") == "OTHER"


def test_other_city_hint_without_country_name():
    assert classify_location_country("Ho Chi Minh City") == "OTHER"


def test_other_city_hint_survives_diacritics():
    """Vietnamese/accented spellings must still match the ASCII marker."""
    assert classify_location_country("Thành phố Hồ Chí Minh") == "OTHER"


def test_foreign_trailing_region_code_not_a_us_state():
    """'Guadalajara, Jal.' - Mexican state abbreviation, must not be
    mistaken for a US state code."""
    assert classify_location_country("Guadalajara, Jal.") == "OTHER"
    assert classify_location_country("Toronto, ON") == "OTHER"


def test_foreign_trailing_region_code_longer_than_four_chars():
    """A trailing abbreviation with a stray period (e.g. 'Chih.') must
    still be recognized once the trailing period is stripped."""
    assert classify_location_country("Juárez, Chih.") == "OTHER"


def test_bare_remote_is_ambiguous_not_guessed():
    assert classify_location_country("Remote") == "UNKNOWN"


def test_empty_location_is_unknown():
    assert classify_location_country("") == "UNKNOWN"
    assert classify_location_country(None) == "UNKNOWN"


def test_other_region_label_is_other():
    assert classify_location_country("Firmware Engineer, Asia") == "OTHER"


def test_ambiguous_region_label_is_unknown_not_guessed():
    """'Europe'/'EMEA' span both EU and non-EU countries - never guessed
    either way."""
    assert classify_location_country("EMEA") == "UNKNOWN"
    assert classify_location_country("Remote, Europe") == "UNKNOWN"


def test_other_city_without_state_style_suffix():
    """'Cork, County Cork' has no comma+short-code suffix the trailing-token
    heuristic can catch - needs the explicit city-hint list. Cork is in
    Ireland, so this is EU, not OTHER."""
    assert classify_location_country("Cork, County Cork") == "EU"
