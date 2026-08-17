"""Generic CandidateProfile model for the web layer.

The matching/rejection/resume/screening engine (app/matching, app/resumes,
app/application_engine) has always worked against a plain dict shaped like
user_data/profile.json, read with .get() and sensible defaults throughout -
that's deliberate (see those modules' docstrings) and this file does not
change it, to avoid regressing a well-tested engine.

What was missing was a single, documented, validated shape for the *web
UI* to construct/edit/serialize against - onboarding forms, the Profile
page, the JSON the browser posts back. That's what CandidateProfile is:
a Pydantic model for the web boundary, permissive by design (extra fields
from older/newer profile.json files round-trip instead of being dropped),
which converts to/from the exact same dict shape the engine already reads.

LOCKED_FACT_FIELDS enumerates the fields that must never be filled in by
CV parsing or AI - see cv_importer.py and README's Privacy & Security
section. is_locked_facts_complete() is what onboarding uses to decide
whether the user still needs to answer the work-authorization step.
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

# Fields that are never guessed by CV parsing or AI - only ever set by an
# explicit user answer during onboarding or the Profile/Visa & Sponsorship
# pages. None (not True/False) means "not answered yet", which the UI must
# render as UNKNOWN, never as a default of False.
LOCKED_FACT_FIELDS = [
    "us_citizen",
    "authorized_to_work_in_us",
    "require_sponsorship",
    "eu_citizen",
    "authorized_to_work_in_eu",
    "willing_to_relocate",
]

# Fields this project will never auto-generate anywhere, for any reason -
# broader than LOCKED_FACT_FIELDS (which is just the profile schema's
# subset); see app/application_engine/field_mapper.py's DEMOGRAPHIC tier
# and screening.py for how these are enforced at form-fill time.
NEVER_AI_GENERATED_TOPICS = [
    "citizenship", "nationality", "visa_status", "work_authorization",
    "immigration_status", "security_clearance", "criminal_history",
    "gender", "ethnicity", "race", "disability", "veteran_status",
    "salary_expectation",
]


class Education(BaseModel):
    model_config = ConfigDict(extra="allow")
    institution: str = ""
    degree: str = ""
    field: str = ""
    status: str = ""
    expected_graduation: Optional[str] = None
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    gpa: Optional[float] = None


class Experience(BaseModel):
    model_config = ConfigDict(extra="allow")
    company: str = ""
    title: str = ""
    location: str = ""
    start_date: str = ""
    end_date: Optional[str] = None
    current: bool = False
    bullets: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class Project(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)


class LanguageSkill(BaseModel):
    model_config = ConfigDict(extra="allow")
    language: str = ""
    level: str = ""


class CandidateProfile(BaseModel):
    """Mirrors user_data/profile.json. extra="allow" so this never lossily
    round-trips a hand-edited or older/newer profile file."""
    model_config = ConfigDict(extra="allow")

    # personal / contact
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    country: str = ""
    city: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    headline: str = ""

    # work_authorization - LOCKED_FACT, see module docstring. Optional[bool]
    # (not bool) is deliberate: None means "not answered", never a guess.
    require_sponsorship: Optional[bool] = None
    authorized_to_work_in_us: Optional[bool] = None
    us_citizen: Optional[bool] = None
    authorized_to_work_in_eu: Optional[bool] = None
    eu_citizen: Optional[bool] = None
    willing_to_relocate: Optional[bool] = None

    # education / experience / projects / skills
    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    focus_areas: list[str] = Field(default_factory=list)
    languages: list[LanguageSkill] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)

    # preferences
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    minimum_salary: Optional[float] = None

    def to_profile_dict(self) -> dict[str, Any]:
        """The exact dict shape app.matching / app.resumes / app.application_engine expect."""
        return self.model_dump(mode="json")

    @classmethod
    def from_profile_dict(cls, data: dict[str, Any]) -> "CandidateProfile":
        return cls.model_validate(data or {})

    def is_locked_facts_complete(self) -> bool:
        """True once every LOCKED_FACT field has an explicit answer (True or
        False - not None). Country-specific fields (eu_*) are only required
        if the user is actually targeting that region; the onboarding route
        decides which subset to require and only calls this after filtering."""
        return all(getattr(self, field) is not None for field in LOCKED_FACT_FIELDS)

    def missing_locked_facts(self, required: Optional[list[str]] = None) -> list[str]:
        fields = required if required is not None else LOCKED_FACT_FIELDS
        return [f for f in fields if getattr(self, f, None) is None]
