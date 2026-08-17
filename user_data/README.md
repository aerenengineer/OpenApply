# user_data/

Everything in this directory is **yours, local-only, and never committed to
git** (see the repo's `.gitignore` - it excludes `user_data/*` entirely
except this file). OpenApply creates the files below the first time it
needs them; none of them ship with real content in the repo.

| Path | Contents |
|---|---|
| `profile.json` | Your contact info, education, experience, skills, work authorization answers |
| `settings.json` | App/engine settings (providers, thresholds, browser mode) |
| `canonical_answers.json` | Reusable screening-question answers |
| `job_preferences.json` | Target roles, locations, keywords, salary floor |
| `custom_companies.json` | Companies you've added beyond the built-in catalog |
| `applications.db` | SQLite database of discovered jobs and applications |
| `resumes/master_resume.json` | Your master resume (source of truth for tailoring) |
| `generated/` | Tailored resumes/cover letters per application |
| `exports/` | CSV exports |
| `uploads/` | Raw CV files you upload during onboarding |
| `logs/` | App logs, action audit log, error screenshots |
| `browser_profile/` | Persistent Playwright/Chromium profile (saved logins, cookies) |

If you ever want a completely clean slate, it's safe to delete this whole
folder (except this README) and re-run onboarding - nothing outside
`user_data/` depends on its contents existing.
