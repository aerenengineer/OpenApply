"""AI provider registry.

get_provider() reads user_data/settings.json's ai_provider/ai_model (falling
back to NoAIProvider) - this is the single place the rest of the app should
go through, rather than importing a concrete provider class directly.
"""
from __future__ import annotations

from typing import Optional

from app.ai.base import AIProvider, GeneratedAnswer
from app.ai.providers import AnthropicProvider, NoAIProvider, OllamaProvider, OpenAIProvider

AVAILABLE_PROVIDERS = ["none", "anthropic", "openai", "ollama"]

_PROVIDER_CLASSES = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "ollama": OllamaProvider,
    "none": NoAIProvider,
}


def get_provider(settings: Optional[dict] = None) -> AIProvider:
    settings = settings or {}
    name = (settings.get("ai_provider") or "none").lower()
    model = settings.get("ai_model") or None
    provider_cls = _PROVIDER_CLASSES.get(name, NoAIProvider)
    try:
        return provider_cls(model=model) if model else provider_cls()
    except TypeError:
        return provider_cls()


__all__ = ["AIProvider", "GeneratedAnswer", "AVAILABLE_PROVIDERS", "get_provider"]
