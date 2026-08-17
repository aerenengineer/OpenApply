"""US work-authorization / visa-sponsorship module.

This is a thin, documented facade over the existing generic engine pieces
that happen to encode US-specific logic today
(``app.utils.geography``'s US/EU/OTHER location classification,
``app.matching.rejection``'s citizenship/clearance hard-rejection rules,
and ``app.sponsorship``'s H-1B-flavored classifier/history import) - it
does not duplicate or reimplement them. The point of this module boundary
is purely organizational: a future ``modules/uk/`` or ``modules/eu/``
package can be added the same way, and country-specific screening-question
phrasing / work-authorization fields can live here instead of being bolted
onto the generic engine.

work_authorization_questions() is what the onboarding flow (see
app/web/routes/onboarding.py) uses to decide which country-specific
questions to ask - kept separate from the CandidateProfile's generic
fields so adding a country never requires changing that schema.
"""
from __future__ import annotations

CODE = "US"
LABEL = "United States"

# Onboarding questions asked only when the user selects the US as a
# current/target country - not baked into the generic onboarding flow, and
# never guessed from a resume (see app/resumes/cv_importer.py).
WORK_AUTHORIZATION_QUESTIONS = [
    {"key": "us_citizen", "label": "Are you a U.S. citizen?", "type": "bool"},
    {"key": "authorized_to_work_in_us", "label": "Are you authorized to work in the United States without sponsorship?", "type": "bool"},
    {"key": "require_sponsorship", "label": "Will you now or in the future require visa sponsorship (e.g. H-1B) to work in the United States?", "type": "bool"},
]


def work_authorization_questions() -> list[dict]:
    return list(WORK_AUTHORIZATION_QUESTIONS)
