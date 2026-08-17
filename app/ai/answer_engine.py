"""Evidence-based answer generation for AI_ASSISTED-tier screening questions
(e.g. "Describe your relevant experience", "Why are you a good fit?").

The rule this module exists to enforce: an answer may only restate what's
already in the candidate's real profile/master resume. It never invents a
technology, employer, metric, or year. Concretely:

  1. Real evidence snippets (skills/experience bullets/projects) are
     collected and scored for relevance to the question text - the same
     keyword-overlap approach app/cover_letter/generator.py already uses.
  2. If an AI provider is configured, it's asked to draft an answer under a
     system prompt that forbids adding any fact not in the evidence block
     it's given.
  3. Either way, the draft answer is checked against the evidence: any
     capitalized/technical-looking token in the answer that doesn't appear
     anywhere in the evidence text is flagged in `unsupported_claims`
     rather than silently trusted.
  4. With no AI provider configured, the answer is assembled directly from
     the evidence text (a template, not a generation) - there's nothing to
     fabricate.
"""
from __future__ import annotations

import re
from typing import Any

from app.ai import GeneratedAnswer, get_provider

_SYSTEM_PROMPT = (
    "You are drafting a short answer to a job application screening question, using ONLY the "
    "candidate evidence provided below. Rules:\n"
    "1. Do not state any skill, technology, employer, project, metric, year, or achievement that "
    "is not explicitly present in the evidence block.\n"
    "2. If the evidence is insufficient to answer well, say so plainly rather than filling the gap.\n"
    "3. Write in first person, 3-6 sentences, plain prose (no markdown).\n"
    "4. Return ONLY the answer text, nothing else."
)

# Small stoplist of common capitalized words that would otherwise trigger a
# false-positive "unsupported claim" (sentence-initial capitalization,
# common pronouns/company-agnostic words).
_COMMON_WORDS = {
    "I", "I'm", "I've", "The", "This", "That", "In", "My", "As", "A", "An",
    "During", "While", "For", "With", "At", "On", "It", "Also", "Overall",
}

_TOKEN_RE = re.compile(r"\b[A-Z][A-Za-z0-9+.#\-]{1,}\b")


def _evidence_text(profile: dict, master: dict) -> tuple[str, list[str]]:
    """Returns (flat lowercase text of all evidence, human-readable evidence list)."""
    evidence: list[str] = []
    texts: list[str] = []

    skills = master.get("skills") or profile.get("skills") or []
    if skills:
        evidence.append(f"Skills: {', '.join(skills)}")
        texts.append(" ".join(skills))

    for entry in master.get("experience") or profile.get("experience") or []:
        company = entry.get("company", "")
        title = entry.get("title", "")
        texts.append(f"{company} {title}")
        bullets = entry.get("bullets", [])
        for b in bullets:
            text = b.get("text", b) if isinstance(b, dict) else b
            if text:
                evidence.append(f"Experience ({title} at {company}): {text}")
                texts.append(str(text))
        techs = entry.get("technologies") or []
        if techs:
            texts.append(" ".join(techs))

    for proj in master.get("projects") or profile.get("projects") or []:
        name = proj.get("name", "")
        desc = proj.get("description", "")
        if desc:
            evidence.append(f"Project ({name}): {desc}")
            texts.append(f"{name} {desc}")
        techs = proj.get("technologies") or []
        if techs:
            texts.append(" ".join(techs))

    for edu in master.get("education") or profile.get("education") or []:
        field = edu.get("field") or edu.get("field_of_study") or ""
        school = edu.get("institution") or edu.get("school") or ""
        if field or school:
            evidence.append(f"Education: {edu.get('degree', '')} {field}, {school}".strip())
            texts.append(f"{field} {school}")

    return " ".join(texts).lower(), evidence


def _rank_evidence(question: str, evidence: list[str], limit: int = 6) -> list[str]:
    q_words = set(re.findall(r"[a-z0-9+#]+", question.lower()))
    scored = []
    for e in evidence:
        e_words = set(re.findall(r"[a-z0-9+#]+", e.lower()))
        score = len(q_words & e_words)
        scored.append((score, e))
    scored.sort(key=lambda x: -x[0])
    ranked = [e for score, e in scored if score > 0][:limit]
    return ranked or evidence[:limit]


def _find_unsupported_claims(answer: str, evidence_text_lower: str) -> list[str]:
    unsupported = []
    for token in _TOKEN_RE.findall(answer):
        if token in _COMMON_WORDS:
            continue
        if token.lower() not in evidence_text_lower:
            unsupported.append(token)
    # de-dupe, preserve order
    seen = set()
    result = []
    for u in unsupported:
        if u not in seen:
            seen.add(u)
            result.append(u)
    return result


def _template_answer(question: str, ranked_evidence: list[str]) -> str:
    if not ranked_evidence:
        return (
            "I don't yet have enough detail in my profile to answer this well - please add relevant "
            "experience/skills/projects on the Profile page, or answer this one yourself."
        )
    bullets = "; ".join(e.split(": ", 1)[-1] for e in ranked_evidence[:4])
    return f"Relevant background: {bullets}."


def generate_evidence_based_answer(
    question: str, profile: dict[str, Any], master_resume: dict[str, Any], settings: dict[str, Any] | None = None,
) -> GeneratedAnswer:
    evidence_text_lower, all_evidence = _evidence_text(profile or {}, master_resume or {})
    ranked = _rank_evidence(question, all_evidence)

    provider = get_provider(settings or {})
    answer_text = None
    if provider.is_available() and provider.name != "none" and ranked:
        prompt = f"Question: {question}\n\nEvidence:\n" + "\n".join(f"- {e}" for e in ranked)
        answer_text = provider.rewrite_text(prompt=prompt, system=_SYSTEM_PROMPT, max_tokens=400)

    ai_generated = answer_text is not None
    if answer_text is None:
        answer_text = _template_answer(question, ranked)

    unsupported = _find_unsupported_claims(answer_text, evidence_text_lower) if ai_generated else []

    confidence = 0
    if ranked:
        confidence = min(90, 40 + 10 * len(ranked)) if ai_generated else min(70, 30 + 10 * len(ranked))
    if unsupported:
        confidence = max(10, confidence - 25)

    return GeneratedAnswer(
        answer=answer_text,
        confidence=confidence,
        evidence=ranked,
        unsupported_claims=unsupported,
        requires_review=True,  # always - this is a draft, the user reviews before it's used
    )
