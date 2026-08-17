# Contributing to OpenApply

Thanks for considering a contribution. OpenApply is a local-first,
privacy-first job application copilot - contributions that keep it that way
are especially welcome.

## Development setup

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

Run the app in web mode:

```bat
python main.py web
```

or the CLI directly (`python main.py discover`, etc. - see `README.md`).

## Running tests

```bat
.venv\Scripts\python.exe -m pytest tests/ -v
```

All tests must pass before a PR is merged. Please add tests for new
behavior, especially anything touching:

- resume/CV parsing
- the sponsorship classifier or hard-rejection rules
- form field risk classification (`SAFE_AUTOFILL` / `PROFILE_FACT` /
  `AI_ASSISTED` / `USER_CONFIRMATION_REQUIRED`)
- anything that reads or writes `user_data/`

## Ground rules for this project specifically

1. **Never fabricate candidate data.** Nothing about a user - name, degree,
   employer, skill, years of experience, certification - may ever be
   invented by a resume tailoring, cover letter, or answer-generation
   feature. If something isn't in `user_data/profile.json` or
   `user_data/resumes/master_resume.json`, it doesn't go in the output.
2. **Never auto-decide LOCKED_FACT fields.** Citizenship, work
   authorization, sponsorship, security clearance, disability/veteran/EEO
   status, and salary are never guessed by AI or heuristics - only read
   verbatim from what the user explicitly confirmed, or left `UNKNOWN` /
   flagged `USER_CONFIRMATION_REQUIRED`.
3. **Never auto-submit LinkedIn or Indeed applications**, in any mode, under
   any settings combination. This is enforced in code
   (`app/application_engine/application_state.py`'s
   `NEVER_AUTO_SUBMIT_PROVIDERS`), not just documentation - keep it that way.
4. **Never bypass or solve a CAPTCHA.** Detection must halt the run with
   `USER_ACTION_REQUIRED`.
5. **Default to `127.0.0.1` binding, ASSISTED mode, and headed (visible)
   browser.** Anything that would silently make the tool more autonomous or
   less visible needs a very good reason and an opt-in setting, not a
   changed default.
6. **Don't put personal data in the repo.** Real names, emails, phone
   numbers, resumes, or API keys never belong in source, fixtures, or
   commit messages. Use `tests/fixtures/` with invented people for test
   data, and run `python tools/pre_publish_check.py` before opening a PR
   that touches anything under `user_data/`-adjacent code paths.

## Pull requests

- Keep PRs focused - one feature/fix per PR is easier to review.
- Explain *why*, not just *what*, in the description.
- If you're adding a new job board / ATS provider, document its status
  honestly (`ACTIVE`, `LIMITED_SUPPORT`, or `NOT_IMPLEMENTED` - see
  `README.md`'s provider table) - never claim `ACTIVE` support you haven't
  actually verified against a live posting.

## Reporting bugs / requesting features

Open a GitHub issue. For anything security-sensitive, see `SECURITY.md`
instead of a public issue.
