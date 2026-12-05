"""Secure DOCX validation and canonical manuscript extraction (Phase 2)."""

from app.modules.document.extractor import ExtractionResult, extract_docx_content
from app.modules.document.validator import ValidatedDocx, sanitize_filename, validate_docx_upload

__all__ = [
    "ExtractionResult",
    "ValidatedDocx",
    "extract_docx_content",
    "sanitize_filename",
    "validate_docx_upload",
]
