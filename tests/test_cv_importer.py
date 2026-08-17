import pytest

from app.resumes.cv_importer import (
    EmptyExtractionError,
    UnsupportedResumeFormat,
    build_master_resume_draft,
    build_profile_draft,
    extract_text,
    split_sections,
)

SAMPLE_RESUME_TEXT = """Jane Doe
jane.doe@example.com | +1 512-555-0199 | linkedin.com/in/janedoe | github.com/janedoe | janedoe.dev

SUMMARY
Embedded systems engineer with a focus on real-time firmware.

EDUCATION
B.S. Electrical Engineering, University of Texas at Austin, 2019-2023

EXPERIENCE
Firmware Engineer Intern, Acme Robotics, Austin TX, Jun 2022 - Aug 2022
- Developed STM32-based motor control firmware using FreeRTOS
- Implemented CAN bus communication protocol

SKILLS
C, C++, Python, STM32, CAN bus, RTOS, PCB Design, Git

PROJECTS
Line-following robot - Built an autonomous robot using PID control
"""


def test_extract_text_rejects_unsupported_extension(tmp_path):
    bad_file = tmp_path / "resume.exe"
    bad_file.write_text("not a resume")
    with pytest.raises(UnsupportedResumeFormat):
        extract_text(bad_file)


def test_extract_text_rejects_near_empty_content(tmp_path):
    empty_file = tmp_path / "resume.txt"
    empty_file.write_text("hi")
    with pytest.raises(EmptyExtractionError):
        extract_text(empty_file)


def test_extract_text_reads_txt_directly(tmp_path):
    path = tmp_path / "resume.txt"
    path.write_text(SAMPLE_RESUME_TEXT, encoding="utf-8")
    text = extract_text(path)
    assert "Jane Doe" in text
    assert "STM32" in text


def test_split_sections_finds_known_headings():
    sections = split_sections(SAMPLE_RESUME_TEXT)
    assert "education" in sections
    assert "experience" in sections
    assert "skills" in sections
    assert "STM32" in sections["experience"]


def test_profile_draft_extracts_contact_fields_not_fabricated():
    draft = build_profile_draft(SAMPLE_RESUME_TEXT, "resume.txt")
    assert draft["email"] == "jane.doe@example.com"
    assert "linkedin.com/in/janedoe" in draft["linkedin"]
    assert "github.com/janedoe" in draft["github"]
    assert draft["portfolio"] == "janedoe.dev"
    assert draft["first_name"] == "Jane"
    assert draft["last_name"] == "Doe"


def test_profile_draft_never_fills_locked_eligibility_fields():
    """The four locked facts must always come out as None (never guessed),
    regardless of what the resume text contains."""
    draft = build_profile_draft(SAMPLE_RESUME_TEXT, "resume.txt")
    assert draft["require_sponsorship"] is None
    assert draft["authorized_to_work_in_us"] is None
    assert draft["us_citizen"] is None
    assert draft["willing_to_relocate"] is None


def test_profile_draft_leaves_structured_experience_empty():
    """Structured experience/education must stay empty - only raw blocks are
    provided for the human to restructure themselves."""
    draft = build_profile_draft(SAMPLE_RESUME_TEXT, "resume.txt")
    assert draft["experience"] == []
    assert draft["education"] == []
    assert len(draft["_experience_blocks"]) >= 1
    assert "Acme Robotics" in draft["_experience_blocks"][0]


def test_profile_draft_skill_candidates_are_split_not_fabricated():
    draft = build_profile_draft(SAMPLE_RESUME_TEXT, "resume.txt")
    assert "STM32" in draft["skills"]
    assert "C++" in draft["skills"]
    # nothing invented beyond what was in the Skills section text
    assert "Rust" not in draft["skills"]


def test_master_resume_draft_shape():
    draft = build_master_resume_draft(SAMPLE_RESUME_TEXT, "resume.txt")
    assert "summary_variants" in draft
    assert "STM32" in draft["skills"]
    assert draft["experience"] == []
