"""Company name normalization and small text helpers used for de-duplication
and matching against sponsor_history / company config."""
from __future__ import annotations

import re

_SUFFIXES = [
    "incorporated", "corporation", "corp", "inc", "llc", "l.l.c", "ltd",
    "limited", "co", "company", "group", "holdings", "holding", "plc",
    "gmbh", "srl", "sa", "nv", "ag", "pllc", "lp", "llp",
]
_SUFFIX_RE = re.compile(
    r"[,\.\s]+(" + "|".join(re.escape(s) for s in _SUFFIXES) + r")\.?$",
    re.IGNORECASE,
)
_PUNCT_RE = re.compile(r"[^\w\s]")
_WS_RE = re.compile(r"\s+")


def normalize_company_name(name: str) -> str:
    """Normalize a company name for equality/matching purposes.

    "Tesla Inc.", "Tesla, Inc.", "TESLA", "Tesla Motors" -> best-effort
    convergence on a comparable key. This is heuristic, not authoritative -
    it is only used to group records, never to alter what is shown to the
    user or stored as the company's official name.
    """
    if not name:
        return ""
    value = name.strip().lower()
    # Strip corporate suffixes iteratively (e.g. "Tesla, Inc." -> "tesla")
    for _ in range(2):
        new_value = _SUFFIX_RE.sub("", value).strip()
        if new_value == value:
            break
        value = new_value
    value = _PUNCT_RE.sub(" ", value)
    value = _WS_RE.sub(" ", value).strip()
    return value


def truncate(text: str, max_len: int = 200) -> str:
    if text is None:
        return ""
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def collapse_whitespace(text: str) -> str:
    if not text:
        return ""
    return _WS_RE.sub(" ", text).strip()
