# Changelog

All notable changes to this project are documented in this file.

## [0.1.0] - 2026-08-17

First public, general-purpose release. This release turns the project from
a single-user personal job-search tool into OpenApply: an open-source,
local-first AI job application copilot anyone can run with their own resume
and preferences.

### Added

- Web UI (FastAPI + Jinja2 + HTMX + Bootstrap 5) served at
  `http://127.0.0.1:8765`, covering Dashboard, Jobs, Discover, Applications,
  Resume, Profile, Answers, Visa/Sponsorship, Settings, Logs, and About.
- First-run onboarding: upload a resume (PDF/DOCX/TXT/RTF), review the
  auto-extracted draft, confirm work-authorization answers separately
  (never guessed from the resume), and set job search preferences.
- `user_data/` as the single local-only data root for profile, settings,
  resumes, generated application materials, exports, logs, and the
  application database - excluded from git entirely.
- Generic `CandidateProfile` data model - no user's personal information is
  hard-coded anywhere in application logic.
- Built-in, non-personal company catalog (`data/public/companies_catalog.json`)
  plus a user-editable custom company list, both feeding the existing
  Greenhouse/Lever/Ashby/SmartRecruiters/company-careers discovery pipeline.
- AI provider abstraction (`app/ai/`) with Anthropic, OpenAI, Ollama/local
  OpenAI-compatible, and a NoAI rule-based fallback - the app works fully
  without any AI provider configured.
- Evidence-based answer engine: AI-assisted answers cite which profile/resume
  entries support each claim and flag unsupported claims for review.
- Versioned SQLite migrations (`app/database/migrations.py`) so existing
  users' databases upgrade in place without data loss.
- `tools/pre_publish_check.py` - a pre-GitHub-publish scanner for leftover
  personal data, secrets, and tracked files that shouldn't be public.
- Application tracker with a user-managed status pipeline (SAVED through
  WITHDRAWN) independent of the internal automation state.

### Changed

- All personal/generated data moved out of `config/`, `resumes/`, `data/`,
  `outputs/`, `reports/`, `logs/`, and `screenshots/` into `user_data/`.
  Repo-shipped templates remain as `*.example.json`.
- `start.bat` now launches the web app and opens the browser automatically;
  the original CLI (`python main.py discover|analyze|shortlist|dashboard|
  export|apply|apply-ready|import-h1b|import-cv`) still works unchanged for
  power users.
- Renamed the project from "US/EU Engineering Job Agent" to **OpenApply**.

### Carried over unchanged (already solid, not rewritten)

Greenhouse/Lever/Ashby/SmartRecruiters providers, duplicate job detection,
sponsorship classifier, H-1B employer history import, hard-rejection rules,
match scoring, resume tailoring + Markdown/DOCX/PDF rendering, cover letter
generation, the Playwright assisted-application engine, form detection/field
mapping, canonical screening questions, CAPTCHA detection, and the full
existing test suite.
