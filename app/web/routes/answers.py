from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.config import load_answers, save_answers

router = APIRouter(prefix="/answers", tags=["answers"])


@router.get("")
async def answers_page(request: Request):
    answers = load_answers()
    return request.app.state.templates.TemplateResponse(
        "answers.html", {"request": request, "answers": answers, "eeo": answers.get("eeo") or {}}
    )


@router.post("")
async def answers_save(
    salary_expectation: str = Form(""),
    how_did_you_hear: str = Form(""),
    gender: str = Form(""),
    race_ethnicity: str = Form(""),
    veteran_status: str = Form(""),
    disability_status: str = Form(""),
):
    answers = load_answers()
    answers["salary_expectation"] = salary_expectation.strip()
    answers["how_did_you_hear"] = how_did_you_hear.strip()

    # EEO/demographic fields: an EMPTY string means "leave unanswered -
    # force USER_ACTION_REQUIRED", not a guess. Only a non-empty explicit
    # choice is ever stored.
    eeo = {
        "gender": gender.strip() or None,
        "race_ethnicity": race_ethnicity.strip() or None,
        "veteran_status": veteran_status.strip() or None,
        "disability_status": disability_status.strip() or None,
    }
    answers["eeo"] = eeo
    save_answers(answers)
    return RedirectResponse(url="/answers", status_code=303)
