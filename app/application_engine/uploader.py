"""File upload helper for resume/cover-letter fields."""
from __future__ import annotations

from pathlib import Path

ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".md", ".txt", ".rtf"}


def upload_file(locator, file_path: Path) -> None:
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"File to upload does not exist: {file_path}")
    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Refusing to upload file with unexpected extension: {file_path}")
    locator.set_input_files(str(file_path))
