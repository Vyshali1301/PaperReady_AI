import io
import zipfile

import pytest

from app.core.config import settings
from app.core.exceptions import AppError
from app.modules.document.validator import sanitize_filename, validate_docx_upload
from tests.conftest import build_docx_bytes

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def test_validate_docx_upload_accepts_valid_docx() -> None:
    payload = build_docx_bytes()
    result = validate_docx_upload(
        filename="manuscript.docx",
        content_type=DOCX_MIME,
        raw_bytes=payload,
    )
    assert result.safe_filename == "manuscript.docx"
    assert result.file_extension == ".docx"
    assert result.file_size == len(payload)
    assert len(result.file_hash) == 64


def test_sanitize_filename_strips_path_traversal_and_unsafe_chars() -> None:
    assert sanitize_filename("../../etc/my paper?.docx") == "my_paper_.docx"
    assert sanitize_filename("C:\\Users\\test\\paper.docx") == "paper.docx"
    assert sanitize_filename("...") == "document.docx"


def test_validate_docx_upload_rejects_invalid_extension() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(filename="paper.pdf", content_type=DOCX_MIME, raw_bytes=b"abc")
    assert exc_info.value.code == "invalid_file_extension"
    assert exc_info.value.status_code == 400


def test_validate_docx_upload_rejects_invalid_content_type() -> None:
    payload = build_docx_bytes()
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(filename="paper.docx", content_type="text/plain", raw_bytes=payload)
    assert exc_info.value.code == "invalid_content_type"
    assert exc_info.value.status_code == 415


def test_validate_docx_upload_rejects_empty_file() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(filename="paper.docx", content_type=DOCX_MIME, raw_bytes=b"")
    assert exc_info.value.code == "empty_file"


def test_validate_docx_upload_rejects_oversized_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 0)
    payload = build_docx_bytes()
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(filename="paper.docx", content_type=DOCX_MIME, raw_bytes=payload)
    assert exc_info.value.code == "file_too_large"
    assert exc_info.value.status_code == 413


def test_validate_docx_upload_rejects_non_zip_content() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(
            filename="fake.docx",
            content_type=DOCX_MIME,
            raw_bytes=b"not a zip file at all",
        )
    assert exc_info.value.code == "invalid_docx_archive"


def test_validate_docx_upload_rejects_zip_with_path_traversal() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document/>")
        zf.writestr("../evil.txt", "malicious")
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(filename="bad.docx", content_type=DOCX_MIME, raw_bytes=buf.getvalue())
    assert exc_info.value.code == "suspicious_archive"


def test_validate_docx_upload_rejects_zip_missing_docx_structure() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "just a plain zip")
    with pytest.raises(AppError) as exc_info:
        validate_docx_upload(filename="plain.docx", content_type=DOCX_MIME, raw_bytes=buf.getvalue())
    assert exc_info.value.code == "invalid_docx_structure"
