from app.resumes.cv_importer import build_profile_draft, extract_text

# A minimal, hand-written RTF document (not from a real person). Real RTF
# writers always delimit a control word from following text with a space
# or newline (a control word's name is grammatically just letters, so
# "\par" directly abutting more letters with no delimiter is not valid
# RTF) - this fixture follows that real-world convention.
SAMPLE_RTF = (
    r"{\rtf1\ansi\deff0" "\n"
    r"{\fonttbl{\f0 Arial;}}" "\n"
    r"\f0\fs24 Jamie Chen\par" "\n"
    r"jamie.chen@example.com | 555-0101\par" "\n"
    r"\par" "\n"
    r"SKILLS\par" "\n"
    r"Java, Spring Boot, PostgreSQL\par" "\n"
    r"}"
)


def test_rtf_text_extraction_strips_control_words(tmp_path):
    path = tmp_path / "resume.rtf"
    path.write_text(SAMPLE_RTF, encoding="utf-8")
    text = extract_text(path)
    assert "Jamie Chen" in text
    assert "jamie.chen@example.com" in text
    assert "\\par" not in text
    assert "\\f0" not in text


def test_rtf_profile_draft_extracts_contact_fields(tmp_path):
    path = tmp_path / "resume.rtf"
    path.write_text(SAMPLE_RTF, encoding="utf-8")
    text = extract_text(path)
    draft = build_profile_draft(text, "resume.rtf")
    assert draft["email"] == "jamie.chen@example.com"
    assert draft["require_sponsorship"] is None  # never guessed
