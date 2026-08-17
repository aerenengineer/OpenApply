"""Cover letter drafting.

Built entirely from real profile/resume content: matched skills, the most
relevant real experience bullets, and real projects. Never invents a claim
about the company (no "I've long admired your mission to...") - it only
ever restates what the job posting itself says it's looking for, next to
what the candidate has actually done.

If ANTHROPIC_API_KEY is configured, the template draft is optionally
polished for tone via app.utils.ai_client under a system prompt that
explicitly forbids adding any new fact. If no key is configured, or the
API call fails for any reason, the plain template draft is used as-is -
this feature is a nice-to-have, not a dependency.
"""
from __future__ import annotations

from typing import Any, Optional

from app.utils.ai_client import rewrite_text
from app.utils.text import split_sentences

TARGET_WORD_RANGE = (200, 300)

_NO_FABRICATION_SYSTEM_PROMPT = (
    "You are polishing the TONE and FLOW of a job-application cover letter draft. "
    "Rules you must follow exactly:\n"
    "1. Do not add any fact, number, technology, company name, employer claim, or achievement "
    "that is not already present in the draft you are given.\n"
    "2. Do not invent enthusiasm about the company beyond what the draft already states.\n"
    "3. Keep it to roughly 200-300 words.\n"
    "4. Keep the same overall structure: greeting, why this role, relevant real experience, closing.\n"
    "5. Return ONLY the final letter text, no preamble, no markdown formatting."
)


def _top_matched_skills(skills: list[str], job_text_lower: str, limit: int = 4) -> list[str]:
    return [s for s in skills if s.lower() in job_text_lower][:limit]


def _relevant_bullets(experience: list[dict], job_text_lower: str, limit: int = 3) -> list[str]:
    scored: list[tuple[int, str]] = []
    for entry in experience:
        bullets = entry.get("bullets", [])
        for b in bullets:
            text = b.get("text", b) if isinstance(b, dict) else b
            if not text:
                continue
            keywords = b.get("keywords", []) if isinstance(b, dict) else []
            score = sum(1 for kw in keywords if kw.lower() in job_text_lower)
            score += 1 if any(word in job_text_lower for word in text.lower().split() if len(word) > 5) else 0
            scored.append((score, text))
    scored.sort(key=lambda x: -x[0])
    return [text for _, text in scored[:limit]]


def _draft_template(job: dict[str, Any], master: dict[str, Any], profile: dict[str, Any]) -> str:
    job_text_lower = f"{job.get('title', '')} {job.get('description', '')} {job.get('requirements', '')}".lower()
    skills = master.get("skills", []) or profile.get("skills", [])
    matched_skills = _top_matched_skills(skills, job_text_lower)
    bullets = _relevant_bullets(master.get("experience", []), job_text_lower)

    title = job.get("title", "this role")
    company = job.get("company", "your team")

    greeting = "Dear Hiring Team,"

    intro_skill_phrase = ""
    if matched_skills:
        intro_skill_phrase = f" with hands-on experience in {', '.join(matched_skills)}"
    para1 = f"I'm writing to apply for the {title} position at {company}. I'm an engineer{intro_skill_phrase}, and the responsibilities described in this posting line up closely with the work I've been doing."

    para2 = ""
    if bullets:
        bullet_text = " ".join(bullets[:3])
        para2 = f"In my recent work, {bullet_text}"

    closing_bits = []
    if profile.get("willing_to_relocate"):
        closing_bits.append("I'm open to relocating for the right opportunity")
    closing_bits.append("I'd welcome the chance to discuss how my background fits this role")
    para3 = ". ".join(b.strip().rstrip(".") for b in closing_bits) + "."

    sign_off = "Thank you for your time and consideration."
    name = f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip()

    parts = [greeting, "", para1]
    if para2:
        parts += ["", para2]
    parts += ["", para3, "", sign_off, "", name or "[Name not set in config/profile.json]"]
    return "\n".join(p for p in parts if p is not None)


def generate_cover_letter(
    job: dict[str, Any],
    master: dict[str, Any],
    profile: dict[str, Any],
    use_ai_polish: bool = True,
) -> str:
    draft = _draft_template(job, master, profile)

    if use_ai_polish:
        polished = rewrite_text(prompt=draft, system=_NO_FABRICATION_SYSTEM_PROMPT)
        if polished:
            return polished

    return draft
