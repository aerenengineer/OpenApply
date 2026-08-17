# OpenApply

**Open-source, local-first AI job application copilot.**

OpenApply finds job postings, analyzes visa-sponsorship likelihood, scores
fit against *your own* real resume, drafts tailored resumes and cover
letters, and assists (never silently auto-submits) with filling out
application forms - all running on your own computer. Your resume, contact
info, work authorization answers, and application history never leave your
machine unless you explicitly enable an AI provider, and even then only
job-description text and your confirmed profile data are sent to it.

> This project started as a single person's personal job-search tool and
> was generalized into OpenApply so anyone can point it at their own resume.
> Nothing about you is ever hard-coded or invented - see [Privacy &
> Security](#privacy--security).

## Features

- **Web UI** at `http://127.0.0.1:8765` - Dashboard, Jobs, Discover,
  Applications, Resume, Profile, Answers, Visa/Sponsorship, Settings, Logs.
- **Resume upload & parsing** - PDF, DOCX, TXT, RTF. Extracted fields are a
  *draft you review and confirm*, never auto-trusted.
- **Job discovery** across Greenhouse, Lever, Ashby, SmartRecruiters, and
  generic company careers pages (public APIs, no scraping fragility), plus
  best-effort discovery-only support for LinkedIn/Indeed.
- **Visa/sponsorship analysis** - keyword + employer-history based
  classification (`CONFIRMED` / `LIKELY` / `UNKNOWN` / `UNLIKELY` / `NO`)
  with a confidence score and cited sources, plus H-1B employer-history CSV
  import (USCIS Employer Data Hub and DOL LCA formats auto-detected).
- **Match scoring** against your real skills/experience/education/location
  preferences, with hard-rejection rules for citizenship/clearance/
  out-of-region requirements you don't meet.
- **Resume tailoring** - reorders and selects from your real master resume
  per job; never invents a skill, employer, or metric. Exports Markdown,
  JSON, DOCX, and ATS-friendly single-column PDF.
- **Cover letter generation** and an evidence-based answer engine for
  screening questions, with AI providers fully optional.
- **Playwright-assisted applications** - opens a real, visible browser,
  fills what it can confidently answer, and stops before Submit for your
  review. Never solves CAPTCHAs. Never auto-submits LinkedIn or Indeed.
- **Application tracker** with a status pipeline (Saved → Applied →
  Interview → Offer/Rejected/Withdrawn) and notes.
- **Works with zero AI configured** - discovery, matching, sponsorship
  analysis, resume tailoring, form autofill, and tracking are all rule-based
  by default. AI (Anthropic, OpenAI, or a local Ollama/OpenAI-compatible
  endpoint) is opt-in, for tone polishing and drafting free-text answers.

## Architecture

```
user_data/                  <- ALL personal data. Never committed. See user_data/README.md
  profile.json               your contact info, education, experience, work authorization
  settings.json               app/engine settings
  canonical_answers.json      reusable screening answers
  job_preferences.json        target roles/locations/salary
  custom_companies.json       companies you've added
  applications.db             SQLite: jobs + applications
  resumes/master_resume.json  source of truth for tailoring
  generated/                  tailored resumes/cover letters per application
  exports/                    CSV exports
  logs/                       app log, action audit log, error screenshots
  browser_profile/            persistent Chromium profile (saved logins)

app/
  web/            FastAPI app: routes, Jinja2 templates, static assets
  database/       SQLite access layer + versioned migrations
  providers/      Greenhouse / Lever / Ashby / SmartRecruiters / company careers / LinkedIn / Indeed / Workday
  matching/       keyword extraction, hard-rejection rules, match scoring
  sponsorship/    sponsorship classifier + H-1B employer history import
  resumes/        CV parsing (cv_importer.py) + tailored resume generation + Markdown/DOCX/PDF rendering
  cover_letter/   cover letter generation
  application_engine/  Playwright browser control, form detection/mapping, screening-question
                        matching, CAPTCHA guard - this is also where evidence-based answer
                        generation and canonical question matching live (screening.py)
  ai/             AI provider abstraction (Anthropic / OpenAI / Ollama / NoAI)
  utils/          shared paths, logging, text/geography helpers
  config.py       user_data/*.json read/write, shared by the CLI and the web app

config/           repo-shipped, non-personal: *.example.json templates, canonical question phrasing
data/public/      repo-shipped, non-personal: built-in company catalog
modules/us/, modules/eu/  country-specific work-authorization question sets (country module
                   architecture - UK/Canada/etc. can be added the same way; not faked here)
main.py           CLI (still fully supported) + `python main.py web`
```

## Requirements

- Python 3.11+
- Windows, macOS, or Linux (Windows is the primary supported platform;
  `setup.bat`/`start.bat` are Windows-first, but the underlying Python app
  is cross-platform)
- ~500 MB disk for the Python environment + Playwright's bundled Chromium

## Installation

### Windows (primary)

```bat
setup.bat
start.bat
```

`setup.bat` creates `.venv`, installs dependencies, installs Playwright's
Chromium, and creates the `user_data/` folder structure. It never touches
existing user data. `start.bat` starts the web server and opens
`http://127.0.0.1:8765` in your default browser.

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
python main.py web
```

Then open `http://127.0.0.1:8765` yourself (no auto-open script is shipped
for non-Windows yet - contributions welcome).

## First run

1. Open `http://127.0.0.1:8765` - you'll land on the onboarding screen.
2. **Upload your resume** (PDF/DOCX/TXT/RTF). OpenApply extracts contact
   info, education, experience, skills, and projects as a **draft**.
3. **Review your profile** - fix anything wrong or missing. Nothing is
   saved as a confirmed fact until you approve it.
4. **Answer work-authorization questions separately** - citizenship, work
   authorization, sponsorship requirements, relocation. These are *never*
   guessed from your resume; you answer them explicitly, once, and they're
   reused (locked) everywhere after that.
5. **Set job preferences** - target roles, locations, minimum salary.
6. You're at the Dashboard. Click **Discover Jobs**, then review matches,
   shortlist, and prepare applications.

## AI providers (optional)

Copy `.env.example` to `.env` and set whichever provider you want, or
configure it from the Settings page (stored in `user_data/settings.json`,
which takes precedence). Supported: **Anthropic**, **OpenAI**, **Ollama /
any OpenAI-compatible local endpoint**. Leave it unset and the app runs in
**No-AI mode** - every feature except free-text AI-assisted answer drafting
and cover-letter tone polishing works exactly the same.

LOCKED_FACT fields (citizenship, work authorization, sponsorship,
clearance, EEO/demographics, salary) are **never** answered by AI, in any
mode, regardless of provider.

## Job discovery: supported sources

| Provider | Status | Notes |
|---|---|---|
| Greenhouse | ACTIVE | Public job-board JSON API |
| Lever | ACTIVE | Public postings JSON API |
| Ashby | ACTIVE | Public job-board JSON API |
| SmartRecruiters | ACTIVE | Public postings API |
| Company careers pages | LIMITED_SUPPORT | Needs per-company CSS selectors, added via Settings |
| LinkedIn | LIMITED_SUPPORT | Discovery only, never auto-submits, stops on any CAPTCHA |
| Indeed | LIMITED_SUPPORT | Same as LinkedIn |
| Workday | NOT_IMPLEMENTED | Per-tenant API shape varies too much for a generic implementation yet |

The built-in company catalog (`data/public/companies_catalog.json`) ships
with dozens of live-verified companies across robotics, aerospace/defense,
autonomous vehicles, electrical/hardware, IoT, and automation/controls -
add your own from the web UI's Discover page (Settings → Companies), which
writes to `user_data/custom_companies.json` without touching the catalog.

## Assisted applications, not autopilot

- Default mode is **ASSISTED**: Playwright opens a real, visible browser
  window, fills whatever it can confidently answer from your profile, and
  **stops before Submit**. You review and click Submit yourself.
- `AUTO_ALLOWED` mode can submit, but only for providers you explicitly
  allow-list in Settings - and LinkedIn/Indeed can never auto-submit,
  hard-coded in `app/application_engine/application_state.py`, not just a
  setting.
- Any CAPTCHA/bot-check halts the run with `USER_ACTION_REQUIRED` - never
  solved or bypassed.

## Privacy & security

- Everything lives in `user_data/` on your machine, excluded from git by
  `.gitignore`. Nothing is uploaded anywhere by default.
- The web server binds to `127.0.0.1` only - never `0.0.0.0` - so it isn't
  reachable from your network, let alone the internet.
- Resume uploads are validated by extension and size, filenames are
  sanitized, and uploaded files are never executed.
- Logs never contain passwords, API keys, tokens, or full cookies (see
  `app/utils/logger.py`'s scrubbing).
- Before pushing this repo (or a fork) to GitHub, run
  `python tools/pre_publish_check.py` - it scans for leftover personal
  data, secrets, and files that shouldn't be tracked.
- See `SECURITY.md` for the vulnerability-reporting process and the full
  list of things this project deliberately refuses to do (CAPTCHA bypass,
  fabricated sensitive answers, LinkedIn/Indeed auto-submit, etc).

## Development

```bat
.venv\Scripts\python.exe -m pytest tests\ -v
.venv\Scripts\python.exe -m pytest tests\ --cov=app --cov-report=term-missing
```

See `CONTRIBUTING.md` for the project's non-negotiable ground rules
(never fabricate candidate data, never auto-decide locked facts, never
auto-submit LinkedIn/Indeed, never bypass CAPTCHAs).

## Known limitations

- Workday isn't implemented (per-tenant API shapes vary too much for a
  generic client yet) - reported honestly as `NOT_IMPLEMENTED`, not faked.
- Country-specific work-authorization logic currently only covers the US
  (`modules/us/`); the module boundary exists for UK/EU/Canada but they
  aren't implemented in this release rather than shipped as fake support.
- Company-careers-page scraping needs per-site CSS selectors; there's no
  generic parser for arbitrary careers pages.
- OCR for scanned/image-only PDF resumes isn't implemented - use a
  text-based PDF/DOCX/TXT/RTF.
- EU-phrased screening-question variants are only partially covered by the
  live Playwright field matcher; US phrasing is the most complete.

## Roadmap

- Workday provider (per-tenant network-interception work)
- Additional country modules (UK, EU, Canada) behind the existing
  `modules/` boundary
- OCR fallback for scanned resumes
- Broader company-careers CSS-selector presets

## License

MIT - see `LICENSE`.
