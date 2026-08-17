"""Employer H-1B sponsorship history import and lookups.

Two import paths:

  - db.import_h1b_csv() - the original simple schema (company_name,
    number_of_petitions, recent_petitions, latest_year, confidence, source).
    Kept exactly as-is for backward compatibility.

  - import_employer_dataset() (this module) - a flexible importer that
    auto-detects and aggregates real-world H-1B datasets by column-header
    keyword matching, so files exported from public sources can be dropped
    in without hand-editing them into our schema first:

      * USCIS H-1B Employer Data Hub style: one row per employer per fiscal
        year, with "Initial Approval"/"Continuing Approval"-style approval
        count columns. Rows are summed per employer across all years found.
      * DOL LCA (Labor Condition Application) disclosure style: one row per
        case, with a CASE_STATUS column. Only rows whose status contains
        "certified" are counted (a certified LCA is what makes H-1B
        sponsorship possible for that role - denied/withdrawn cases aren't
        evidence of sponsorship).

    If neither shape is recognized, nothing is imported and a clear warning
    explains why - never a fabricated guess at what the columns mean.

    Column names in real exports vary in casing/spacing/parenthetical notes
    ("Employer (Petitioner) Name" vs "employer_name" vs "Employer"), so
    matching is alias + substring based, not an exact string match.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from app.database.db import get_sponsor_history, import_h1b_csv, upsert_sponsor_history
from app.utils.normalize import normalize_company_name
from app.utils.paths import H1B_USER_CSV_PATH as DEFAULT_CSV_PATH

EMPLOYER_ALIASES = [
    "company_name", "employer", "employer name", "employer (petitioner) name",
    "petitioner name", "petitioner", "employer_name",
]
YEAR_ALIASES = ["fiscal year", "fiscal_year", "year", "latest_year"]
APPROVAL_ALIASES = [
    "initial approval", "initial approvals", "continuing approval", "continuing approvals",
    "approval", "approvals",
]
STATUS_ALIASES = ["case_status", "status", "case status"]
DATE_ALIASES = ["decision_date", "case_submitted", "employment_start_date", "received_date", "decision date"]


@dataclass
class ImportSummary:
    rows_processed: int
    employers_updated: int
    source_format: str
    warnings: list[str] = field(default_factory=list)


def _find_column(normalized_fields: dict[str, str], aliases: list[str]) -> Optional[str]:
    for alias in aliases:
        if alias in normalized_fields:
            return normalized_fields[alias]
    for field_lower, original in normalized_fields.items():
        if any(alias in field_lower for alias in aliases):
            return original
    return None


def _find_all_columns(normalized_fields: dict[str, str], aliases: list[str]) -> list[str]:
    matched = []
    for field_lower, original in normalized_fields.items():
        if any(alias in field_lower for alias in aliases):
            matched.append(original)
    return matched


def _extract_year(value) -> Optional[int]:
    if not value:
        return None
    match = re.search(r"(19|20)\d{2}", str(value))
    return int(match.group(0)) if match else None


def _to_int(value) -> int:
    if value is None or value == "":
        return 0
    try:
        return int(float(str(value).replace(",", "").strip()))
    except ValueError:
        return 0


def _estimate_confidence(total: int, recent: int, latest_year: Optional[int]) -> int:
    """Heuristic, not a statistical model: more petitions and more recent
    filings both raise confidence that CURRENT sponsorship is plausible,
    but this is still employer-level history, never a per-posting guarantee."""
    base = 30
    volume_score = min(40, total // 5)
    recency_score = 0
    if latest_year:
        age = date.today().year - latest_year
        if age <= 1:
            recency_score = 25
        elif age <= 3:
            recency_score = 15
        elif age <= 5:
            recency_score = 5
    return max(10, min(95, base + volume_score + recency_score))


def _aggregate_and_upsert(conn, agg: dict, source_label: str) -> int:
    updated = 0
    for entry in agg.values():
        years = sorted(entry["by_year"].keys())
        latest_year = years[-1] if years else None
        recent = entry["by_year"].get(latest_year, 0) if latest_year else entry["total"]
        confidence = _estimate_confidence(entry["total"], recent, latest_year)
        upsert_sponsor_history(conn, {
            "company_name": entry["display_name"],
            "h1b_history": 1,
            "number_of_petitions": entry["total"],
            "recent_petitions": recent,
            "latest_year": latest_year,
            "confidence": confidence,
            "source": source_label,
        })
        updated += 1
    return updated


def _import_petition_count_format(
    conn, csv_path: Path, employer_col: str, year_col: Optional[str],
    approval_cols: list[str], source_label: str,
) -> tuple[int, int]:
    agg: dict = defaultdict(lambda: {"total": 0, "by_year": defaultdict(int), "display_name": None})
    rows_processed = 0

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            employer_name = (row.get(employer_col) or "").strip()
            if not employer_name:
                continue
            rows_processed += 1

            year = _extract_year(row.get(year_col)) if year_col else None
            approvals = sum(_to_int(row.get(col)) for col in approval_cols)

            key = normalize_company_name(employer_name)
            entry = agg[key]
            if entry["display_name"] is None:
                entry["display_name"] = employer_name
            entry["total"] += approvals
            if year:
                entry["by_year"][year] += approvals

    updated = _aggregate_and_upsert(conn, agg, source_label)
    return rows_processed, updated


def _import_case_level_format(
    conn, csv_path: Path, employer_col: str, status_col: str,
    date_or_year_col: Optional[str], source_label: str,
) -> tuple[int, int]:
    agg: dict = defaultdict(lambda: {"total": 0, "by_year": defaultdict(int), "display_name": None})
    rows_processed = 0

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            employer_name = (row.get(employer_col) or "").strip()
            if not employer_name:
                continue
            rows_processed += 1

            status = (row.get(status_col) or "").strip().lower()
            if "certif" not in status:
                continue  # only certified LCAs count as sponsorship evidence

            year = _extract_year(row.get(date_or_year_col)) if date_or_year_col else None
            key = normalize_company_name(employer_name)
            entry = agg[key]
            if entry["display_name"] is None:
                entry["display_name"] = employer_name
            entry["total"] += 1
            if year:
                entry["by_year"][year] += 1

    updated = _aggregate_and_upsert(conn, agg, source_label)
    return rows_processed, updated


def import_employer_dataset(conn, csv_path: Path, source_label: Optional[str] = None) -> ImportSummary:
    """Auto-detect and import a real-world H-1B employer dataset. Falls back
    to the original simple-schema importer if the file already matches it."""
    csv_path = Path(csv_path)
    source_label = source_label or csv_path.name
    warnings: list[str] = []

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
    normalized = {fn.strip().lower(): fn for fn in fieldnames}

    if "company_name" in normalized:
        count = import_h1b_csv(conn, csv_path)
        return ImportSummary(count, count, "simple (company_name schema)", warnings)

    employer_col = _find_column(normalized, EMPLOYER_ALIASES)
    if not employer_col:
        warnings.append(
            "Could not find an employer-name column (tried: " + ", ".join(EMPLOYER_ALIASES) +
            "). No rows imported - fix the header or use the simple company_name schema."
        )
        return ImportSummary(0, 0, "unrecognized", warnings)

    approval_cols = _find_all_columns(normalized, APPROVAL_ALIASES)
    year_col = _find_column(normalized, YEAR_ALIASES)
    status_col = _find_column(normalized, STATUS_ALIASES)
    date_col = _find_column(normalized, DATE_ALIASES)

    if approval_cols:
        rows, updated = _import_petition_count_format(conn, csv_path, employer_col, year_col, approval_cols, source_label)
        return ImportSummary(rows, updated, "petition-count (USCIS Employer Data Hub style)", warnings)

    if status_col:
        rows, updated = _import_case_level_format(conn, csv_path, employer_col, status_col, date_col or year_col, source_label)
        return ImportSummary(rows, updated, "case-level (DOL LCA disclosure style)", warnings)

    warnings.append(
        "Found an employer column but no approval-count or case-status column - don't know how "
        "to aggregate this file's evidence of sponsorship. No rows imported."
    )
    return ImportSummary(0, 0, "unrecognized", warnings)


def lookup(conn, company_name: str):
    """Look up sponsor_history for a company, normalizing the name the same
    way the importers do."""
    return get_sponsor_history(conn, company_name)


def import_default_csv(conn, csv_path: Optional[Path] = None) -> int:
    path = csv_path or DEFAULT_CSV_PATH
    if not path.exists():
        return 0
    summary = import_employer_dataset(conn, path)
    return summary.employers_updated


__all__ = [
    "lookup", "import_default_csv", "import_employer_dataset", "ImportSummary",
    "normalize_company_name", "DEFAULT_CSV_PATH",
]
