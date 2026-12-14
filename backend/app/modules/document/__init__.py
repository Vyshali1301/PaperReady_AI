"""Secure DOCX/PDF validation and canonical manuscript extraction."""

from app.modules.document.extractor import ExtractionResult, extract_docx_content
from app.modules.document.pdf_extractor import extract_pdf_content
from app.modules.document.validator import (
    ValidatedDocx,
    sanitize_filename,
    validate_docx_upload,
    validate_manuscript_upload,
    validate_pdf_upload,
)

__all__ = [
    "ExtractionResult",
    "ValidatedDocx",
    "extract_docx_content",
    "extract_pdf_content",
    "sanitize_filename",
    "validate_docx_upload",
    "validate_manuscript_upload",
    "validate_pdf_upload",
]
