"""Concrete AI providers: Anthropic, OpenAI, Ollama/OpenAI-compatible, NoAI.

All API keys come from environment variables (.env) - never hard-coded,
never logged, never written to user_data/ in plaintext by this module.
"""
from __future__ import annotations

import os
from typing import Optional

from dotenv import load_dotenv

from app.ai.base import AIProvider

load_dotenv()


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-5"):
        self.model = model
        self._client = None
        self._checked = False

    def _get_client(self):
        if self._checked:
            return self._client
        self._checked = True
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            return None
        try:
            import anthropic
        except ImportError:
            return None
        self._client = anthropic.Anthropic(api_key=api_key)
        return self._client

    def is_available(self) -> bool:
        return self._get_client() is not None

    def rewrite_text(self, prompt: str, system: str, max_tokens: int = 700) -> Optional[str]:
        client = self._get_client()
        if client is None:
            return None
        try:
            response = client.messages.create(
                model=self.model, max_tokens=max_tokens, system=system,
                messages=[{"role": "user", "content": prompt}],
            )
            parts = [b.text for b in response.content if getattr(b, "type", "") == "text"]
            return "\n".join(parts).strip() or None
        except Exception:
            return None


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, model: str = "gpt-4o-mini"):
        self.model = model
        self._client = None
        self._checked = False

    def _get_client(self):
        if self._checked:
            return self._client
        self._checked = True
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return None
        try:
            import openai
        except ImportError:
            return None
        self._client = openai.OpenAI(api_key=api_key)
        return self._client

    def is_available(self) -> bool:
        return self._get_client() is not None

    def rewrite_text(self, prompt: str, system: str, max_tokens: int = 700) -> Optional[str]:
        client = self._get_client()
        if client is None:
            return None
        try:
            response = client.chat.completions.create(
                model=self.model, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            )
            return (response.choices[0].message.content or "").strip() or None
        except Exception:
            return None


class OllamaProvider(AIProvider):
    """Ollama or any other OpenAI-compatible local server (LM Studio, vLLM,
    ...) - uses the openai SDK pointed at a local base_url, no real API key
    required."""
    name = "ollama"

    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None):
        self.model = model or os.getenv("OPENAI_COMPATIBLE_MODEL", "llama3.1")
        self.base_url = base_url or os.getenv("OPENAI_COMPATIBLE_BASE_URL", "http://localhost:11434/v1")
        self._client = None
        self._checked = False

    def _get_client(self):
        if self._checked:
            return self._client
        self._checked = True
        try:
            import openai
        except ImportError:
            return None
        self._client = openai.OpenAI(api_key="not-needed", base_url=self.base_url)
        return self._client

    def is_available(self) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            client.models.list()
            return True
        except Exception:
            return False

    def rewrite_text(self, prompt: str, system: str, max_tokens: int = 700) -> Optional[str]:
        client = self._get_client()
        if client is None:
            return None
        try:
            response = client.chat.completions.create(
                model=self.model, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            )
            return (response.choices[0].message.content or "").strip() or None
        except Exception:
            return None


class NoAIProvider(AIProvider):
    """Always available, never calls out anywhere. Every feature in
    OpenApply must work with this provider active - it's the default."""
    name = "none"

    def is_available(self) -> bool:
        return True

    def rewrite_text(self, prompt: str, system: str, max_tokens: int = 700) -> Optional[str]:
        return None
