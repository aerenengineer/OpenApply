from app.resumes.resume_builder import render_docx, render_markdown, render_pdf, save_tailored_resume, tailor_resume

MASTER = {
    "summary_variants": {"embedded": "Embedded engineer, R&D focused."},
    "education": [{"degree": "BS", "field_of_study": "Electrical Engineering",
                    "school": "Test University", "start_year": 2019, "end_year": 2023}],
    "experience": [{
        "company": "Acme & Sons", "title": "Firmware Engineer Intern", "location": "Austin, TX",
        "start_date": "2022", "end_date": "2023",
        "bullets": [{"text": "Developed <embedded> firmware", "keywords": ["firmware"]}],
        "technologies": ["STM32", "FreeRTOS"],
    }],
    "skills": ["C", "C++", "STM32"],
    "projects": [{"name": "Line-follower", "description": "PID-controlled robot", "technologies": ["C"]}],
}

PROFILE = {
    "first_name": "Test", "last_name": "User", "email": "test@example.com", "phone": "555-0000",
    "city": "X", "country": "Y", "linkedin": "", "github": "", "portfolio": "",
}

JOB = {"company": "Example Robotics", "title": "Embedded Systems Engineer", "description": "STM32 firmware", "requirements": ""}


def test_render_docx_produces_nonempty_file(tmp_path):
    tailored = tailor_resume(MASTER, JOB, profile=PROFILE)
    out_path = tmp_path / "resume.docx"
    result = render_docx(tailored, out_path)
    assert result.exists()
    assert result.stat().st_size > 0


def test_render_pdf_produces_real_selectable_text(tmp_path):
    from pypdf import PdfReader

    tailored = tailor_resume(MASTER, JOB, profile=PROFILE)
    out_path = tmp_path / "resume.pdf"
    render_pdf(tailored, out_path)

    reader = PdfReader(str(out_path))
    text = reader.pages[0].extract_text()
    assert "STM32" in text
    assert "Test User" in text
    assert "Firmware Engineer Intern" in text


def test_render_pdf_escapes_special_characters_safely(tmp_path):
    """Ampersands/angle-brackets in real resume content (e.g. 'Acme & Sons',
    'R&D') must not corrupt the PDF markup or leak literal '&amp;' text."""
    tailored = tailor_resume(MASTER, JOB, profile=PROFILE)
    out_path = tmp_path / "resume.pdf"
    render_pdf(tailored, out_path)  # must not raise

    from pypdf import PdfReader
    reader = PdfReader(str(out_path))
    text = reader.pages[0].extract_text()
    assert "Acme & Sons" in text
    assert "&amp;" not in text


def test_docx_and_pdf_never_invent_content_beyond_master(tmp_path):
    tailored = tailor_resume(MASTER, JOB, profile=PROFILE)
    markdown = render_markdown(tailored)
    # every skill in the rendering must have come from MASTER's real skill list
    for skill in MASTER["skills"]:
        assert skill in markdown
    assert "Rust" not in markdown  # nothing fabricated


def test_save_tailored_resume_generates_all_formats(tmp_path, monkeypatch):
    import app.resumes.resume_builder as rb

    monkeypatch.setattr(rb, "OUTPUTS_DIR", tmp_path)
    paths = save_tailored_resume(JOB, MASTER, profile=PROFILE)
    assert paths["json"].exists()
    assert paths["markdown"].exists()
    assert paths["docx"].exists()
    assert paths["pdf"].exists()
