import hashlib
import io
import os
import re
import zipfile
from dataclasses import dataclass

from fastapi import status

from app.core.config import settings
from app.core.exceptions import AppError

ALLOWED_DOCX_CONTENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
}
ALLOWED_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/octet-stream",
}

REQUIRED_DOCX_ENTRIES = {"[Content_Types].xml", "word/document.xml"}
MAX_COMPRESSION_RATIO = 100
RATIO_CHECK_MIN_UNCOMPRESSED_BYTES = 1024 * 1024  # 1 MB


@dataclass(frozen=True)
class ValidatedDocx:
    """Result of validating an uploaded DOCX payload."""

    safe_filename: str
    file_extension: str
    content_type: str
    file_size: int
    file_hash: str
    raw_bytes: bytes


def sanitize_filename(raw_filename: str | None) -> str:
    """Return a safe single-segment filename without path traversal or control characters."""
    if not raw_filename:
        return "document.docx"

    # Normalize both Unix and Windows separators before taking basename
    normalized = raw_filename.replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", normalized).strip("._")
    if not cleaned:
        return "document.docx"

    if len(cleaned) > 255:
        stem, ext = os.path.splitext(cleaned)
        cleaned = f"{stem[: 255 - len(ext)]}{ext}"
    return cleaned


def _is_suspicious_member_name(name: str) -> bool:
    """Detect path traversal or absolute paths inside a ZIP archive."""
    if not name or name.startswith(("/", "\\")):
        return True
    if ":" in name.split("/")[0]:
        return True
    parts = name.replace("\\", "/").split("/")
    return any(part == ".." for part in parts)


def validate_docx_upload(
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
) -> ValidatedDocx:
    """Validate uploaded bytes as a safe, non-empty, well-formed DOCX archive."""
    safe_name = sanitize_filename(filename)
    _, ext = os.path.splitext(safe_name)
    ext_lower = ext.lower()

    if ext_lower != ".docx":
        raise AppError(
            "Only .docx files are supported.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_file_extension",
        )

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    if normalized_ct not in ALLOWED_DOCX_CONTENT_TYPES:
        raise AppError(
            "Unsupported content type. Expected a DOCX document.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            code="invalid_content_type",
        )

    file_size = len(raw_bytes)
    if file_size == 0:
        raise AppError(
            "Uploaded file is empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="empty_file",
        )

    max_upload_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file_size > max_upload_bytes:
        raise AppError(
            f"Uploaded file exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            code="file_too_large",
        )

    # Validate ZIP container and DOCX structure
    buffer = io.BytesIO(raw_bytes)
    if not zipfile.is_zipfile(buffer):
        raise AppError(
            "Uploaded file is not a valid DOCX archive.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_docx_archive",
        )

    buffer.seek(0)
    max_uncompressed_bytes = settings.MAX_DOCX_UNCOMPRESSED_SIZE_MB * 1024 * 1024
    try:
        with zipfile.ZipFile(buffer, "r") as zf:
            infos = zf.infolist()
            if len(infos) > settings.MAX_DOCX_ARCHIVE_FILES:
                raise AppError(
                    "DOCX archive contains too many entries and was rejected for safety.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="suspicious_archive",
                )

            total_uncompressed = 0
            entry_names: set[str] = set()
            for info in infos:
                if _is_suspicious_member_name(info.filename):
                    raise AppError(
                        "DOCX archive contains unsafe entry paths.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                        code="suspicious_archive",
                    )
                if info.flag_bits & 0x1:
                    raise AppError(
                        "Encrypted DOCX archives are not supported.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                        code="encrypted_archive",
                    )
                if (
                    info.file_size >= RATIO_CHECK_MIN_UNCOMPRESSED_BYTES
                    and info.compress_size > 0
                    and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO
                ):
                    raise AppError(
                        "DOCX archive failed compression safety checks.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                        code="suspicious_archive",
                    )
                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed_bytes:
                    raise AppError(
                        "DOCX archive uncompressed size exceeds safety limit.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                        code="suspicious_archive",
                    )
                entry_names.add(info.filename)

            corrupt_entry = zf.testzip()
            if corrupt_entry is not None:
                raise AppError(
                    "DOCX archive is corrupted.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="corrupt_archive",
                )

            if not REQUIRED_DOCX_ENTRIES.issubset(entry_names):
                raise AppError(
                    "Archive is missing required DOCX structure files.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="invalid_docx_structure",
                )
    except zipfile.BadZipFile as exc:
        raise AppError(
            "Uploaded file is not a valid DOCX archive.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_docx_archive",
        ) from exc

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    return ValidatedDocx(
        safe_filename=safe_name,
        file_extension=ext_lower,
        content_type=normalized_ct,
        file_size=file_size,
        file_hash=file_hash,
        raw_bytes=raw_bytes,
    )


def validate_pdf_upload(
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
) -> ValidatedDocx:
    """Validate uploaded bytes as a safe, non-empty, unencrypted PDF document."""
    import pymupdf

    safe_name = sanitize_filename(filename or "document.pdf")
    _, ext = os.path.splitext(safe_name)
    ext_lower = ext.lower()

    if ext_lower != ".pdf":
        raise AppError(
            "Only .docx and .pdf files are supported.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_file_extension",
        )

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    if normalized_ct not in ALLOWED_PDF_CONTENT_TYPES:
        raise AppError(
            "Unsupported content type. Expected a PDF document.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            code="invalid_content_type",
        )

    file_size = len(raw_bytes)
    if file_size == 0:
        raise AppError(
            "Uploaded file is empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="empty_file",
        )

    max_upload_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file_size > max_upload_bytes:
        raise AppError(
            f"Uploaded file exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            code="file_too_large",
        )

    if b"%PDF-" not in raw_bytes[:1024]:
        raise AppError(
            "Uploaded file is not a valid PDF document.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_pdf_file",
        )

    try:
        pdf_doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise AppError(
            "Uploaded file is not a valid or readable PDF document.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_pdf_file",
        ) from exc

    try:
        if pdf_doc.needs_pass:
            raise AppError(
                "Encrypted or password-protected PDFs are not supported.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="encrypted_pdf",
            )
        if pdf_doc.page_count == 0:
            raise AppError(
                "Uploaded PDF contains zero pages.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="empty_pdf",
            )
    finally:
        pdf_doc.close()

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    return ValidatedDocx(
        safe_filename=safe_name,
        file_extension=ext_lower,
        content_type=normalized_ct,
        file_size=file_size,
        file_hash=file_hash,
        raw_bytes=raw_bytes,
    )


def validate_manuscript_upload(
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
) -> ValidatedDocx:
    """Validate uploaded bytes as either a DOCX or PDF manuscript."""
    safe_name = sanitize_filename(filename)
    _, ext = os.path.splitext(safe_name)
    ext_lower = ext.lower()
    if ext_lower == ".pdf":
        return validate_pdf_upload(filename=filename, content_type=content_type, raw_bytes=raw_bytes)
    if ext_lower == ".docx":
        return validate_docx_upload(filename=filename, content_type=content_type, raw_bytes=raw_bytes)
    raise AppError(
        "Only .docx and .pdf files are supported.",
        status_code=status.HTTP_400_BAD_REQUEST,
        code="invalid_file_extension",
    )
