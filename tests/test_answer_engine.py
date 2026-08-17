from app.ai.answer_engine import generate_evidence_based_answer

PROFILE = {"skills": ["Python", "PostgreSQL"], "experience": [], "projects": [], "education": []}
MASTER = {
    "skills": ["Python", "PostgreSQL"],
    "experience": [{
        "company": "Widget Corp", "title": "Backend Engineer",
        "bullets": [{"text": "Built a Python service handling PostgreSQL queries.", "keywords": ["python", "postgresql"]}],
        "technologies": ["Python", "PostgreSQL"],
    }],
    "projects": [], "education": [],
}


def test_noai_mode_produces_answer_from_evidence_with_no_unsupported_claims():
    result = generate_evidence_based_answer(
        "Describe your backend experience.", PROFILE, MASTER, settings={"ai_provider": "none"},
    )
    assert result.answer
    assert result.evidence
    assert result.unsupported_claims == []
    assert result.requires_review is True


def test_no_evidence_available_says_so_instead_of_fabricating():
    result = generate_evidence_based_answer(
        "Describe your quantum computing experience.", {}, {}, settings={"ai_provider": "none"},
    )
    assert "don't yet have enough detail" in result.answer or "enough detail" in result.answer
    assert result.evidence == []
    assert result.confidence == 0


def test_ai_generated_answer_with_fabricated_tech_is_flagged_unsupported(monkeypatch):
    class FakeFabricatingProvider:
        name = "fake"

        def is_available(self):
            return True

        def rewrite_text(self, prompt, system, max_tokens=400):
            # Invents "Kubernetes" and "Rust" - neither is anywhere in the evidence.
            return "I have strong experience with Python, Kubernetes, and Rust in production."

    import app.ai.answer_engine as answer_engine_module
    monkeypatch.setattr(answer_engine_module, "get_provider", lambda settings: FakeFabricatingProvider())

    result = generate_evidence_based_answer(
        "Describe your backend experience.", PROFILE, MASTER, settings={"ai_provider": "fake"},
    )
    assert "Kubernetes" in result.unsupported_claims
    assert "Rust" in result.unsupported_claims
    assert "Python" not in result.unsupported_claims  # this one IS backed by evidence


def test_ai_generated_answer_fully_backed_by_evidence_has_no_unsupported_claims(monkeypatch):
    class FakeHonestProvider:
        name = "fake"

        def is_available(self):
            return True

        def rewrite_text(self, prompt, system, max_tokens=400):
            return "I built a Python service at Widget Corp handling PostgreSQL queries."

    import app.ai.answer_engine as answer_engine_module
    monkeypatch.setattr(answer_engine_module, "get_provider", lambda settings: FakeHonestProvider())

    result = generate_evidence_based_answer(
        "Describe your backend experience.", PROFILE, MASTER, settings={"ai_provider": "fake"},
    )
    assert result.unsupported_claims == []
