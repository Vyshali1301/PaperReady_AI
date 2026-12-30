from collections import Counter
import re
from typing import Any

import pymupdf

from app.modules.document.extractor import ExtractionResult

PDF_EXTRACTION_LIMITATIONS = [
    "OCR is not implemented in Stage B; scanned or image-only PDF pages cannot be converted to searchable text.",
    "PDF extraction relies on embedded text blocks and bounding boxes; complex equations and multi-column reading order may require manual verification.",
    "Formal table-cell structure is not parsed from PDF vector lines in Stage B.",
]

_HEADING_PATTERN = re.compile(
    r"^(?:abstract|introduction|related\s+work|literature\s+review|methodology|methods|results|discussion|conclusion|acknowledg(?:e)?ments|references|\d+(?:\.\d+)*\.?\s+[A-Z].+)$",
    re.I,
)


def _looks_like_heading(text: str) -> tuple[bool, int | None]:
    stripped = text.strip()
    if not stripped or len(stripped) > 120 or "\n" in stripped:
        return False, None
    if _HEADING_PATTERN.match(stripped):
        return True, 1
    return False, None


def extract_pdf_content(
    *,
    raw_bytes: bytes,
    original_filename: str,
    file_size: int,
) -> ExtractionResult:
    """Extract page-by-page text, blocks, bounding boxes, and scanned-page flags using PyMuPDF."""
    try:
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Unable to parse PDF document: {exc}") from exc

    try:
        raw_meta = doc.metadata or {}
        page_count = doc.page_count
        metadata: dict[str, Any] = {
            "original_filename": original_filename,
            "file_size": file_size,
            "title": raw_meta.get("title") or None,
            "author": raw_meta.get("author") or None,
            "subject": raw_meta.get("subject") or None,
            "created": raw_meta.get("creationDate") or None,
            "modified": raw_meta.get("modDate") or None,
            "page_count": page_count,
            "ocr_available": False,
        }

        pages: list[dict[str, Any]] = []
        paragraphs: list[dict[str, Any]] = []
        headings: list[dict[str, Any]] = []
        ordered_blocks: list[dict[str, Any]] = []
        scanned_pages: list[int] = []
        total_images = 0
        p_idx = 0
        order = 0
        current_section: str | None = None
        font_family_counts: Counter[str] = Counter()
        font_size_counts: Counter[float] = Counter()
        two_col_hits = 0
        single_col_hits = 0
        first_page_size_in: tuple[float, float] | None = None

        for zero_idx in range(page_count):
            page_num = zero_idx + 1
            page = doc.load_page(zero_idx)
            rect = page.rect
            if first_page_size_in is None:
                first_page_size_in = (round(float(rect.width) / 72.0, 2), round(float(rect.height) / 72.0, 2))
            page_images = len(page.get_images(full=False))
            total_images += page_images

            # Inspect font spans and column layout from PyMuPDF dict
            text_dict = page.get_text("dict") or {}
            mid_x = float(rect.width) / 2.0
            left_blocks = 0
            right_blocks = 0
            for blk_d in text_dict.get("blocks", []):
                if blk_d.get("type") != 0:
                    continue
                bbox = blk_d.get("bbox")
                if bbox and len(bbox) == 4:
                    bx0, _, bx1, _ = bbox
                    if bx1 < mid_x + 15:
                        left_blocks += 1
                    elif bx0 > mid_x - 15:
                        right_blocks += 1
                for line_d in blk_d.get("lines", []):
                    for span_d in line_d.get("spans", []):
                        stext = (span_d.get("text") or "").strip()
                        if not stext:
                            continue
                        fname = span_d.get("font")
                        fsize = span_d.get("size")
                        if fname:
                            font_family_counts[str(fname)] += len(stext)
                        if fsize:
                            font_size_counts[round(float(fsize), 1)] += len(stext)
            if left_blocks >= 2 and right_blocks >= 2:
                two_col_hits += 1
            elif left_blocks + right_blocks > 0:
                single_col_hits += 1

            # Sort blocks top-to-bottom, left-to-right for deterministic reading order
            raw_blocks = page.get_text("blocks") or []
            text_blocks_raw = [
                b for b in raw_blocks if len(b) >= 7 and b[6] == 0 and (b[4] or "").strip()
            ]
            text_blocks_raw.sort(key=lambda b: (round(float(b[1]), 1), round(float(b[0]), 1)))

            page_blocks: list[dict[str, Any]] = []
            page_text_parts: list[str] = []
            page_char_cursor = 0

            for b_idx, blk in enumerate(text_blocks_raw):
                x0, y0, x1, y1 = [round(float(v), 2) for v in blk[:4]]
                raw_text = str(blk[4]).rstrip("\r\n")
                clean_text = raw_text.strip()
                if not clean_text:
                    continue

                if page_text_parts:
                    page_char_cursor += 1  # newline separator in page_text
                b_start = page_char_cursor
                b_end = b_start + len(raw_text)
                page_char_cursor = b_end
                page_text_parts.append(raw_text)

                is_heading, level = _looks_like_heading(clean_text)
                if is_heading:
                    current_section = clean_text

                page_blocks.append(
                    {
                        "block_index": b_idx,
                        "page_number": page_num,
                        "bbox": [x0, y0, x1, y1],
                        "text": clean_text,
                        "raw_text": raw_text,
                        "char_start": 0,
                        "char_end": len(raw_text),
                        "page_char_start": b_start,
                        "page_char_end": b_end,
                        "section": current_section,
                    }
                )

                paragraphs.append(
                    {
                        "index": p_idx,
                        "page_number": page_num,
                        "block_index": b_idx,
                        "bbox": [x0, y0, x1, y1],
                        "text": clean_text,
                        "raw_text": raw_text,
                        "style": "Heading 1" if is_heading else "Normal",
                        "is_heading": is_heading,
                        "heading_level": level,
                        "section": current_section,
                    }
                )
                if is_heading:
                    headings.append(
                        {
                            "index": p_idx,
                            "level": level,
                            "text": clean_text,
                            "page_number": page_num,
                        }
                    )
                ordered_blocks.append(
                    {
                        "order": order,
                        "block_type": "paragraph",
                        "index": p_idx,
                        "page_number": page_num,
                    }
                )
                p_idx += 1
                order += 1

            page_text = "\n".join(page_text_parts)
            is_scanned_page = len(page_text.strip()) < 20 and page_images > 0
            if is_scanned_page:
                scanned_pages.append(page_num)

            pages.append(
                {
                    "page_number": page_num,
                    "width": round(float(rect.width), 2),
                    "height": round(float(rect.height), 2),
                    "text": page_text,
                    "char_count": len(page_text),
                    "image_count": page_images,
                    "is_scanned": is_scanned_page,
                    "blocks": page_blocks,
                }
            )
    finally:
        doc.close()

    non_empty_paragraphs = sum(1 for p in paragraphs if p["text"])
    has_scanned_pages = len(scanned_pages) > 0
    is_fully_scanned = page_count > 0 and len(scanned_pages) == page_count

    warnings: list[str] = []
    if not metadata["title"]:
        warnings.append("Document metadata 'title' is missing.")
    if not metadata["author"]:
        warnings.append("Document metadata 'author' is missing.")
    if has_scanned_pages:
        warnings.append(
            f"Detected scanned or image-based content on page(s) {scanned_pages}; "
            "OCR is not available in Stage B, so text extraction and anchors are unavailable for those pages."
        )
    if non_empty_paragraphs == 0 and not has_scanned_pages:
        warnings.append("PDF contains no extractable text.")

    pdf_w_in, pdf_h_in = first_page_size_in if first_page_size_in else (None, None)
    pdf_page_size_label: str | None = None
    if pdf_w_in is not None and pdf_h_in is not None:
        if abs(pdf_w_in - 8.5) <= 0.15 and abs(pdf_h_in - 11.0) <= 0.15:
            pdf_page_size_label = "US Letter"
        elif abs(pdf_w_in - 8.27) <= 0.15 and abs(pdf_h_in - 11.69) <= 0.15:
            pdf_page_size_label = "A4"
        else:
            pdf_page_size_label = f"{pdf_w_in}x{pdf_h_in} in"

    pdf_col_count = 2 if two_col_hits > 0 and two_col_hits >= single_col_hits else 1
    formatting_profile: dict[str, Any] = {
        "source_format": "pdf",
        "page_size": pdf_page_size_label,
        "width_in": pdf_w_in,
        "height_in": pdf_h_in,
        "margins_in": None,
        "margins_verifiable": False,
        "column_count": pdf_col_count,
        "column_layout": "double-column" if pdf_col_count >= 2 else "single-column",
        "column_spacing_in": None,
        "dominant_font_family": font_family_counts.most_common(1)[0][0] if font_family_counts else None,
        "dominant_font_size_pt": font_size_counts.most_common(1)[0][0] if font_size_counts else None,
        "font_families": [k for k, _ in font_family_counts.most_common(5)],
        "font_sizes_pt": [k for k, _ in font_size_counts.most_common(5)],
        "line_spacing": None,
        "line_spacing_verifiable": False,
        "page_count": page_count,
        "page_count_verifiable": page_count > 0,
        "equation_count": None,
    }

    content: dict[str, Any] = {
        "pages": pages,
        "paragraphs": paragraphs,
        "headings": headings,
        "tables": [],
        "ordered_blocks": ordered_blocks,
        "scanned_detection": {
            "has_scanned_pages": has_scanned_pages,
            "is_fully_scanned": is_fully_scanned,
            "scanned_pages": scanned_pages,
            "ocr_required": has_scanned_pages,
            "ocr_available": False,
        },
        "structure": {
            "paragraph_count": len(paragraphs),
            "non_empty_paragraph_count": non_empty_paragraphs,
            "heading_count": len(headings),
            "table_count": 0,
            "section_count": len(headings),
            "page_count": page_count,
            "scanned_page_count": len(scanned_pages),
            "embedded_image_count": total_images,
        },
        "formatting_profile": formatting_profile,
        "warnings": warnings,
        "limitations": PDF_EXTRACTION_LIMITATIONS,
    }

    return ExtractionResult(
        metadata=metadata,
        content=content,
        has_warnings=len(warnings) > 0,
    )
