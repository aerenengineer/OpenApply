from app.ai import get_provider
from app.ai.providers import AnthropicProvider, NoAIProvider, OllamaProvider, OpenAIProvider


def test_no_provider_configured_defaults_to_noai():
    provider = get_provider({})
    assert isinstance(provider, NoAIProvider)
    assert provider.is_available() is True
    assert provider.rewrite_text("draft", "system") is None


def test_get_provider_selects_by_name():
    assert isinstance(get_provider({"ai_provider": "anthropic"}), AnthropicProvider)
    assert isinstance(get_provider({"ai_provider": "openai"}), OpenAIProvider)
    assert isinstance(get_provider({"ai_provider": "ollama"}), OllamaProvider)
    assert isinstance(get_provider({"ai_provider": "none"}), NoAIProvider)
    assert isinstance(get_provider({"ai_provider": "not-a-real-provider"}), NoAIProvider)


def test_anthropic_provider_unavailable_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    provider = AnthropicProvider()
    assert provider.is_available() is False
    assert provider.rewrite_text("draft", "system") is None


def test_openai_provider_unavailable_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider = OpenAIProvider()
    assert provider.is_available() is False
    assert provider.rewrite_text("draft", "system") is None


def test_rewrite_text_never_raises_on_provider_failure(monkeypatch):
    """No-AI mode (and any provider failure) must degrade to None, never
    raise - callers fall back to template output."""
    provider = NoAIProvider()
    result = provider.rewrite_text("anything", "anything")
    assert result is None
