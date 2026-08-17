#!/usr/bin/env python
"""Pre-publish safety scan for OpenApply.

Run this before pushing to a public GitHub repo (and any time you're about
to `git add .`):

    python tools/pre_publish_check.py

It does NOT modify anything - it only reports. Checks performed:

  1. Nothing under user_data/ (other than README.md) would actually be
     picked up by `git add` - i.e. .gitignore is doing its job. If this
     isn't a git repository yet, falls back to a textual sanity check that
     .gitignore contains the user_data/ exclusion rule.
  2. .env is not tracked/trackable.
  3. No obvious secret-shaped strings (API keys, tokens) anywhere in
     source-looking files (skips user_data/, .venv/, .git/, node_modules/).
  4. No leftover *.db/*.sqlite3 files outside user_data/.
  5. No screenshots left outside user_data/logs/screenshots/.
  6. Committed config/*.json templates don't contain populated
     personal-looking values (a real email address) - i.e. someone didn't
     accidentally save their real data over profile.example.json.

Exits 0 and prints PASS if clean. Exits 1 and prints BLOCKED plus every
finding otherwise. This is a heuristic safety net, not a guarantee - always
also eyeball `git status` / `git diff` yourself before pushing.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]

SKIP_DIR_NAMES = {".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}

# tests/ legitimately contains fake-secret-shaped strings (to test this very
# detector) and synthetic fixture people - excluded from the secrets/PII
# scan specifically, not from the other checks below.
SECRET_SCAN_SKIP_DIR_NAMES = SKIP_DIR_NAMES | {"tests"}

SECRET_PATTERNS = [
    ("Anthropic API key", re.compile(r"sk-ant-[A-Za-z0-9\-_]{20,}")),
    ("OpenAI API key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("Generic 'password ='/'secret ='/'api_key =' assignment with a real-looking value",
     re.compile(r"(?i)\b(password|secret|api[_-]?key|token)\b\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{12,}[\"']?")),
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

TEXT_EXTENSIONS = {".py", ".json", ".md", ".html", ".js", ".txt", ".bat", ".sh", ".cfg", ".ini", ".env"}

ALLOWED_USER_DATA_FILES = {"README.md", ".gitkeep"}


def _is_git_repo() -> bool:
    return (ROOT_DIR / ".git").exists()


def _iter_repo_files():
    for path in ROOT_DIR.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if "user_data" in path.parts:
            continue  # checked separately, and is *expected* to hold real data
        yield path


def check_user_data_dir() -> list[str]:
    """Verify nothing real under user_data/ would actually be committed."""
    findings: list[str] = []
    user_data = ROOT_DIR / "user_data"
    if not user_data.exists():
        return findings

    if not _is_git_repo():
        gitignore_path = ROOT_DIR / ".gitignore"
        gitignore = gitignore_path.read_text(encoding="utf-8") if gitignore_path.exists() else ""
        if "user_data/*" not in gitignore:
            findings.append(
                ".gitignore does not contain a `user_data/*` exclusion rule - add one before "
                "running `git init` / `git add`."
            )
        return findings

    try:
        result = subprocess.run(
            # --untracked-files=all: without this, git collapses an entirely
            # untracked directory to one line (the directory itself) instead
            # of listing each file inside it, which would hide exactly the
            # kind of individual real-data files this check exists to catch.
            ["git", "status", "--porcelain", "--untracked-files=all", "--ignored=matching", "--", "user_data"],
            cwd=ROOT_DIR, capture_output=True, text=True, check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        findings.append(f"Could not run `git status` to verify user_data/ tracking: {exc}")
        return findings

    for line in result.stdout.splitlines():
        status, _, rel_path = line.partition(" ")
        rel_path = rel_path.strip().strip('"')
        # "??" = untracked and NOT ignored -> `git add -A` would pick it up.
        if status.strip() == "??" and Path(rel_path).name not in ALLOWED_USER_DATA_FILES:
            findings.append(f"NOT git-ignored, would be committed: {rel_path}")
    return findings


def check_env_file() -> list[str]:
    findings = []
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return findings
    if _is_git_repo():
        result = subprocess.run(
            ["git", "check-ignore", "-q", ".env"], cwd=ROOT_DIR,
        )
        if result.returncode != 0:
            findings.append(".env exists AND is not git-ignored - it would be committed. Fix .gitignore.")
    else:
        findings.append(".env exists at repo root - confirm .gitignore excludes it before `git init`.")
    return findings


def check_stray_db_files() -> list[str]:
    findings = []
    for pattern in ("*.db", "*.sqlite", "*.sqlite3"):
        for path in ROOT_DIR.rglob(pattern):
            if any(part in SKIP_DIR_NAMES for part in path.parts) or "user_data" in path.parts:
                continue
            findings.append(f"Database file outside user_data/: {path.relative_to(ROOT_DIR)}")
    return findings


def check_stray_screenshots() -> list[str]:
    findings = []
    for path in ROOT_DIR.rglob("*.png"):
        if any(part in SKIP_DIR_NAMES for part in path.parts) or "user_data" in path.parts:
            continue
        findings.append(f"Screenshot outside user_data/: {path.relative_to(ROOT_DIR)}")
    return findings


def check_secrets_and_pii() -> list[str]:
    findings = []
    for path in _iter_repo_files():
        if any(part in SECRET_SCAN_SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                findings.append(f"{path.relative_to(ROOT_DIR)}: looks like it contains a {label}")

        # Only *.example.json / committed config templates are checked for
        # accidentally-real PII - source code legitimately mentions "email"
        # as a field name, which is not itself a finding.
        is_template = path.name.endswith(".example.json")
        is_config_dir = "config" in path.parts and path.suffix == ".json"
        if is_template or is_config_dir:
            try:
                data = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                data = None
            if isinstance(data, dict):
                flat = json.dumps(data)
                if EMAIL_RE.search(flat) and "example.com" not in flat and "@example" not in flat:
                    findings.append(f"{path.relative_to(ROOT_DIR)}: contains what looks like a real "
                                     "email address in a template/committed config file")
    return findings


def main() -> int:
    all_findings: list[str] = []
    all_findings += check_user_data_dir()
    all_findings += check_env_file()
    all_findings += check_stray_db_files()
    all_findings += check_stray_screenshots()
    all_findings += check_secrets_and_pii()

    if not all_findings:
        print("PASS")
        print("No obvious personal data, secrets, or stray tracked files found.")
        if not _is_git_repo():
            print("(Not a git repository yet - re-run this after `git init` for a precise "
                  "'would this actually be committed' check.)")
        print("This is a heuristic check, not a guarantee - also run `git status` yourself.")
        return 0

    print("BLOCKED")
    print()
    print("Potential private data found:")
    for finding in all_findings:
        print(f"  - {finding}")
    print()
    print(f"{len(all_findings)} issue(s). Fix these before pushing to a public repository.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
