"""Document location anchoring and DOCX/PDF annotation utilities (Phase 6B)."""

from app.modules.annotations.anchoring import AnchorCandidate, match_finding_to_document
from app.modules.annotations.docx_annotator import (
    AnnotationInput,
    AnnotationOutcome,
    DocxAnnotationResult,
    generate_annotated_docx,
)
from app.modules.annotations.pdf_annotator import (
    PDF_SEVERITY_COLOR_MAP,
    PdfAnnotationInputError,
    PdfAnnotationResult,
    generate_annotated_pdf,
)

__all__ = [
    "AnchorCandidate",
    "AnnotationInput",
    "AnnotationOutcome",
    "DocxAnnotationResult",
    "PDF_SEVERITY_COLOR_MAP",
    "PdfAnnotationInputError",
    "PdfAnnotationResult",
    "generate_annotated_docx",
    "generate_annotated_pdf",
    "match_finding_to_document",
]
