"""AI provider abstraction.

Every provider implements the same small interface. LOCKED_FACT fields
(citizenship, work authorization, sponsorship, clearance, EEO/demographics,
salary) never go through any of this, in any mode - that's enforced in
app/application_engine/screening.py and field_mapper.py, not here; this
module only ever produces free-text drafts for AI_ASSISTED-tier questions
and cover-letter tone polishing, both of which the user reviews before
anything is submitted.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from pydantic import BaseModel, Field


class GeneratedAnswer(BaseModel):
    """See app/ai/answer_engine.py for how this is built. evidence lists
    which real profile/resume entries support the answer; unsupported_claims
    lists anything in the answer text that evidence couldn't back up (and
    should generally be stripped before display)."""
    answer: str = ""
    confidence: int = 0  # 0-100
    evidence: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    requires_review: bool = True


class AIProvider(ABC):
    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """True if this provider is actually configured and usable (has a
        key / a reachable endpoint) - never raises."""

    @abstractmethod
    def rewrite_text(self, prompt: str, system: str, max_tokens: int = 700) -> Optional[str]:
        """Free-text rewrite/polish under a system prompt. Returns None on
        any failure or when unavailable - callers must fall back to the
        template/rule-based output, never block on this."""
