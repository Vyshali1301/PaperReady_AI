from dataclasses import dataclass
import hashlib
from typing import Any

import pymupdf

from app.models.annotation import AnnotationStatus
from app.modules.annotations.docx_annotator import (
    FUZZY_ANNOTATION_MIN_CONFIDENCE,
    AnnotationInput,
    AnnotationOutcome,
    build_reviewer_comment_text,
)

PDF_SEVERITY_COLOR_MAP: dict[str, tuple[str, tuple[float, float, float]]] = {
    "high": ("red", (0.95, 0.35, 0.35)),
    "medium": ("yellow", (1.0, 0.85, 0.2)),
    "low": ("cyan", (0.35, 0.85, 0.95)),
    "info": ("cyan", (0.35, 0.85, 0.95)),
}


class PdfAnnotationInputError(ValueError):
    """Raised when the input PDF is invalid, corrupted, or encrypted."""


@dataclass(frozen=True)
class PdfAnnotationResult:
    """Validated generated PDF bytes plus per-finding outcomes."""

    pdf_bytes: bytes
    file_size: int
    file_hash: str
    applied_count: int
    skipped_count: int
    outcomes: list[AnnotationOutcome]


def _is_valid_bbox(bbox: list[float] | None) -> bool:
    if not bbox or len(bbox) != 4:
        return False
    try:
        x0, y0, x1, y1 = [float(v) for v in bbox]
    except (TypeError, ValueError):
        return False
    return x1 > x0 and y1 > y0


def _union_rect_from_quads(quads: list[pymupdf.Quad]) -> pymupdf.Rect:
    rect = pymupdf.Rect(quads[0].rect)
    for q in quads[1:]:
        rect.include_rect(q.rect)
    return rect


def _rects_significantly_overlap(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    inter = a & b
    if inter.is_empty:
        return False
    min_area = min(a.get_area(), b.get_area())
    if min_area <= 0:
        return False
    return (inter.get_area() / min_area) > 0.25


def _is_page_scanned(page: pymupdf.Page, page_num: int, scanned_pages: set[int]) -> bool:
    if page_num in scanned_pages:
        return True
    text_len = len((page.get_text("text") or "").strip())
    img_count = len(page.get_images(full=False))
    return text_len < 20 and img_count > 0


def _validate_generated_pdf(
    pdf_bytes: bytes,
    *,
    expected_pages: int,
    applied_checks: list[tuple[int, str]],
) -> None:
    """Reopen generated PDF with PyMuPDF and verify page count and genuine highlight annotations."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        if doc.page_count != expected_pages:
            raise ValueError(
                f"Generated PDF page count mismatch ({doc.page_count} != {expected_pages})."
            )
        if not applied_checks:
            return

        contents_by_page: dict[int, list[str]] = {}
        for page_num in {p for p, _ in applied_checks}:
            page = doc.load_page(page_num - 1)
            page_contents: list[str] = []
            for annot in page.annots() or []:
                if annot.type and annot.type[0] == 8:  # PDF Highlight annotation
                    page_contents.append((annot.info or {}).get("content", ""))
            contents_by_page[page_num] = page_contents

        for page_num, finding_id in applied_checks:
            if not any(finding_id in txt for txt in contents_by_page.get(page_num, [])):
                raise ValueError(
                    f"Generated PDF missing verified highlight annotation for finding '{finding_id}' on page {page_num}."
                )
    finally:
        doc.close()


def _skipped_outcome(
    item: AnnotationInput,
    *,
    status_value: str,
    reason: str,
) -> AnnotationOutcome:
    return AnnotationOutcome(
        anchor_id=item.anchor_id,
        finding_id=item.finding_id,
        analysis_module=item.analysis_module,
        annotation_type="report_only",
        annotation_status=status_value,
        exact_excerpt=item.exact_excerpt,
        comment_text=None,
        highlight_color=None,
        severity=item.severity,
        match_method=item.matching_method,
        confidence=item.matching_confidence,
        reason=reason,
        page_number=item.page_number,
        bbox=item.bbox,
    )


def generate_annotated_pdf(
    original_pdf_bytes: bytes,
    items: list[AnnotationInput],
    *,
    extracted_content: dict[str, Any] | None = None,
) -> PdfAnnotationResult:
    """
    Generate a separate reviewed PDF with PyMuPDF Highlight annotations and
    genuine PDF popup reviewer comments. Never modifies `original_pdf_bytes`.
    """
    if not original_pdf_bytes or not original_pdf_bytes.lstrip().startswith(b"%PDF-"):
        raise PdfAnnotationInputError("File is not a valid PDF document.")

    try:
        doc = pymupdf.open(stream=original_pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise PdfAnnotationInputError(f"Unable to open PDF document: {exc}") from exc

    try:
        if doc.is_encrypted or doc.needs_pass:
            raise PdfAnnotationInputError(
                "Encrypted or password-protected PDFs are not supported for annotation."
            )

        page_count = doc.page_count
        scanned_info = (extracted_content or {}).get("scanned_detection") or {}
        scanned_pages: set[int] = {int(p) for p in (scanned_info.get("scanned_pages") or [])}
        is_fully_scanned = bool(scanned_info.get("is_fully_scanned"))

        outcomes: list[AnnotationOutcome] = []
        applied_rects_by_page: dict[int, list[pymupdf.Rect]] = {}
        applied_checks: list[tuple[int, str]] = []
        seen_finding_ids: set[str] = set()
        applied_count = 0

        for item in items:
            if item.finding_id in seen_finding_ids:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_OVERLAP.value,
                        reason="Duplicate finding skipped to prevent duplicate PDF annotations.",
                    )
                )
                continue
            seen_finding_ids.add(item.finding_id)

            if item.page_number is not None and item.page_number in scanned_pages:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_UNSUPPORTED.value,
                        reason=f"Page {item.page_number} is scanned or image-only; OCR is required before text highlighting.",
                    )
                )
                continue

            if item.matching_method in ("UNANCHORED", "SECTION_ONLY"):
                if is_fully_scanned:
                    outcomes.append(
                        _skipped_outcome(
                            item,
                            status_value=AnnotationStatus.SKIPPED_UNSUPPORTED.value,
                            reason="PDF is scanned or image-only; OCR is required to anchor and highlight text.",
                        )
                    )
                else:
                    outcomes.append(
                        _skipped_outcome(
                            item,
                            status_value=AnnotationStatus.SKIPPED_UNANCHORED.value,
                            reason=f"Anchor method '{item.matching_method}' is report-only and cannot be safely highlighted.",
                        )
                    )
                continue

            if item.matching_method == "FUZZY" and item.matching_confidence < FUZZY_ANNOTATION_MIN_CONFIDENCE:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_AMBIGUOUS.value,
                        reason="Fuzzy match confidence below conservative annotation threshold.",
                    )
                )
                continue

            if item.page_number is None or item.page_number < 1 or item.page_number > page_count:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_UNANCHORED.value,
                        reason="Anchor lacks a valid PDF page number.",
                    )
                )
                continue

            page = doc.load_page(item.page_number - 1)
            if _is_page_scanned(page, item.page_number, scanned_pages):
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_UNSUPPORTED.value,
                        reason=f"Page {item.page_number} is scanned or image-only; OCR is required before text highlighting.",
                    )
                )
                continue

            if not _is_valid_bbox(item.bbox):
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_UNANCHORED.value,
                        reason="Anchor lacks valid bounding-box coordinates.",
                    )
                )
                continue

            excerpt = (item.exact_excerpt or "").strip()
            if not excerpt:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_UNANCHORED.value,
                        reason="Anchor lacks an exact text excerpt to highlight.",
                    )
                )
                continue

            clip_rect = pymupdf.Rect(item.bbox)
            block_text = page.get_text("text", clip=clip_rect) or ""
            if block_text.lower().count(excerpt.lower()) > 1:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_AMBIGUOUS.value,
                        reason="Repeated identical excerpt inside the target PDF block cannot be uniquely highlighted.",
                    )
                )
                continue

            quads = page.search_for(excerpt, clip=clip_rect, quads=True)
            if not quads:
                norm_excerpt = " ".join(excerpt.split())
                if norm_excerpt and norm_excerpt != excerpt:
                    if " ".join(block_text.split()).lower().count(norm_excerpt.lower()) > 1:
                        outcomes.append(
                            _skipped_outcome(
                                item,
                                status_value=AnnotationStatus.SKIPPED_AMBIGUOUS.value,
                                reason="Repeated normalized excerpt inside the target PDF block.",
                            )
                        )
                        continue
                    quads = page.search_for(norm_excerpt, clip=clip_rect, quads=True)

            if not quads:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_UNANCHORED.value,
                        reason="Exact text excerpt could not be located inside the anchored bounding box.",
                    )
                )
                continue

            union_rect = _union_rect_from_quads(quads)
            prev_rects = applied_rects_by_page.get(item.page_number, [])
            if any(_rects_significantly_overlap(union_rect, r) for r in prev_rects):
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.SKIPPED_OVERLAP.value,
                        reason="Overlaps an already-applied PDF highlight on the same page.",
                    )
                )
                continue

            color_name, color_rgb = PDF_SEVERITY_COLOR_MAP.get(
                item.severity.lower(),
                ("yellow", (1.0, 0.85, 0.2)),
            )
            comment_text = build_reviewer_comment_text(item)

            try:
                annot = page.add_highlight_annot(quads)
                annot.set_colors(stroke=color_rgb)
                annot.set_opacity(0.45)
                annot.set_info(
                    title="PaperReady AI",
                    content=comment_text,
                    subject=f"{item.analysis_module} | {item.finding_id}",
                )
                annot.update()
            except Exception as exc:
                outcomes.append(
                    _skipped_outcome(
                        item,
                        status_value=AnnotationStatus.FAILED.value,
                        reason=f"PDF annotation creation failed: {exc.__class__.__name__}",
                    )
                )
                continue

            applied_rects_by_page.setdefault(item.page_number, []).append(union_rect)
            applied_checks.append((item.page_number, item.finding_id))
            applied_count += 1
            annot_bbox = [
                round(float(union_rect.x0), 2),
                round(float(union_rect.y0), 2),
                round(float(union_rect.x1), 2),
                round(float(union_rect.y1), 2),
            ]
            outcomes.append(
                AnnotationOutcome(
                    anchor_id=item.anchor_id,
                    finding_id=item.finding_id,
                    analysis_module=item.analysis_module,
                    annotation_type="highlight_and_comment",
                    annotation_status=AnnotationStatus.APPLIED.value,
                    exact_excerpt=item.exact_excerpt,
                    comment_text=comment_text,
                    highlight_color=color_name,
                    severity=item.severity,
                    match_method=item.matching_method,
                    confidence=item.matching_confidence,
                    reason=None,
                    page_number=item.page_number,
                    bbox=annot_bbox,
                )
            )

        pdf_bytes = doc.tobytes(garbage=3, deflate=True)
        _validate_generated_pdf(
            pdf_bytes,
            expected_pages=page_count,
            applied_checks=applied_checks,
        )
    finally:
        doc.close()

    skipped_count = len(outcomes) - applied_count
    return PdfAnnotationResult(
        pdf_bytes=pdf_bytes,
        file_size=len(pdf_bytes),
        file_hash=hashlib.sha256(pdf_bytes).hexdigest(),
        applied_count=applied_count,
        skipped_count=skipped_count,
        outcomes=outcomes,
    )
