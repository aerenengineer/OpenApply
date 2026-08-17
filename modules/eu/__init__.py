"""EU work-authorization / visa-sponsorship module.

Same facade pattern as ``modules.us`` - see that module's docstring. EU
support (unlike UK/Canada) is real and implemented in the generic engine
today: ``app.utils.geography`` classifies the 27 current EU member states
specifically (UK/Switzerland/Norway/Turkey are deliberately treated as
``OTHER``, not EU), and ``app.matching.rejection`` / ``CandidateProfile``
already carry ``eu_citizen`` / ``authorized_to_work_in_eu`` alongside the US
fields.
"""
from __future__ import annotations

CODE = "EU"
LABEL = "European Union"

WORK_AUTHORIZATION_QUESTIONS = [
    {"key": "eu_citizen", "label": "Are you a citizen of an EU member state?", "type": "bool"},
    {"key": "authorized_to_work_in_eu", "label": "Are you authorized to work in the EU without sponsorship?", "type": "bool"},
]


def work_authorization_questions() -> list[dict]:
    return list(WORK_AUTHORIZATION_QUESTIONS)
