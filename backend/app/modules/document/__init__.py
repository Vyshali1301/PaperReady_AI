"""Secure DOCX/PDF validation and canonical manuscript extraction."""

from app.modules.document.extractor import ExtractionResult, extract_docx_content
from app.modules.document.ooxml_compat import (
    NormalizedDocxPackage,
    OoxmlFormat,
    OoxmlPackageError,
    prepare_docx_for_processing,
)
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
    "NormalizedDocxPackage",
    "OoxmlFormat",
    "OoxmlPackageError",
    "ValidatedDocx",
    "extract_docx_content",
    "extract_pdf_content",
    "prepare_docx_for_processing",
    "sanitize_filename",
    "validate_docx_upload",
    "validate_manuscript_upload",
    "validate_pdf_upload",
]
