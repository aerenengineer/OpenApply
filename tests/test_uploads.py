import pytest

from app.utils.uploads import UploadRejected, save_resume_upload, validate_resume_extension


def test_validate_resume_extension_accepts_supported_types():
    for name in ("resume.pdf", "resume.docx", "resume.txt", "resume.md", "resume.rtf"):
        assert validate_resume_extension(name) == "." + name.rsplit(".", 1)[-1]


def test_validate_resume_extension_rejects_legacy_doc_with_clear_message():
    with pytest.raises(UploadRejected, match="Legacy .doc"):
        validate_resume_extension("old_resume.doc")


def test_validate_resume_extension_rejects_unsupported():
    with pytest.raises(UploadRejected):
        validate_resume_extension("resume.exe")


def test_save_resume_upload_rejects_empty_file(tmp_path, monkeypatch):
    import app.utils.uploads as uploads_module
    monkeypatch.setattr(uploads_module, "UPLOADS_DIR", tmp_path)
    with pytest.raises(UploadRejected, match="empty"):
        save_resume_upload("resume.txt", b"")


def test_save_resume_upload_rejects_oversized_file(tmp_path, monkeypatch):
    import app.utils.uploads as uploads_module
    monkeypatch.setattr(uploads_module, "UPLOADS_DIR", tmp_path)
    monkeypatch.setattr(uploads_module, "MAX_UPLOAD_BYTES", 100)
    with pytest.raises(UploadRejected, match="too large"):
        save_resume_upload("resume.txt", b"x" * 200)


def test_save_resume_upload_sanitizes_filename_and_stays_in_uploads_dir(tmp_path, monkeypatch):
    import app.utils.uploads as uploads_module
    monkeypatch.setattr(uploads_module, "UPLOADS_DIR", tmp_path)

    malicious_name = "../../../etc/passwd.txt"
    saved = save_resume_upload(malicious_name, b"hello world")

    assert saved.parent.resolve() == tmp_path.resolve()
    assert ".." not in saved.name
    assert saved.read_bytes() == b"hello world"
