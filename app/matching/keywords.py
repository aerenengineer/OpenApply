"""Search query generation for discovery.

Combines target role titles with visa/sponsorship terminology into the
kind of query strings a human job-seeker would type, per the project spec
(role + "visa sponsorship", plus H1B/OPT/new-grad variants).
"""
from __future__ import annotations

CORE_SPONSORSHIP_QUALIFIERS = [
    '"visa sponsorship"',
    '"H1B"',
    '"H-1B"',
    '"sponsorship available"',
    '"work visa"',
]

EXTRA_TERMS = [
    "immigration sponsorship", "OPT", "STEM OPT", "international candidates",
    "new grad", "entry level",
]


def build_search_queries(target_roles: list[str], max_queries: int | None = None) -> list[str]:
    """Generate 'role' + sponsorship-qualifier query strings.

    e.g. '"embedded engineer" "visa sponsorship"'
    """
    queries: list[str] = []
    for role in target_roles:
        role_q = f'"{role.lower()}"'
        for qualifier in CORE_SPONSORSHIP_QUALIFIERS:
            queries.append(f"{role_q} {qualifier}")
    if max_queries:
        queries = queries[:max_queries]
    return queries


def role_title_keywords(target_roles: list[str]) -> list[str]:
    """Plain role-title keyword list (no sponsorship qualifiers) - used by
    ATS providers to filter a company's job list down to relevant titles."""
    return list(dict.fromkeys(target_roles))  # de-duplicated, order preserved
