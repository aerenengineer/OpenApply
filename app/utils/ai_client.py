"""Thin backward-compatible wrapper over app.ai's provider abstraction.

Every AI-assisted feature in this project (cover letter polishing,
contextual screening answers) must degrade gracefully to a pure
template/rule-based implementation when no API key is configured, and must
never be used for LOCKED FACT fields (citizenship, sponsorship,
authorization, relocation) - those only ever come from user_data/profile.json
and user_data/canonical_answers.json.

New code should prefer app.ai.get_provider() directly; this module exists
so app/cover_letter/generator.py's `rewrite_text` import keeps working.
"""
from __future__ import annotations

from typing import Optional

from app.ai import get_provider
from app.config import load_settings


def rewrite_text(
    prompt: str,
    system: str,
    model: str = "claude-sonnet-5",
    max_tokens: int = 700,
) -> Optional[str]:
    """Ask the configured AI provider to rewrite/polish text under a strict
    system prompt. Returns None (caller must fall back to template output)
    on any failure or when no provider is configured."""
    settings = load_settings()
    # Preserve the pre-0.1.0 default behavior of "polish if a key happens to
    # be set" for users who haven't explicitly picked a provider yet in
    # Settings - once they set ai_provider, that choice always wins.
    if not settings.get("ai_provider"):
        settings = dict(settings, ai_provider="anthropic", ai_model=model)
    provider = get_provider(settings)
    return provider.rewrite_text(prompt, system, max_tokens=max_tokens)
