import io
import zipfile
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph


PHASE2_LIMITATIONS = [
    "DOCX XML extraction does not perform visual rendering; exact page counts are not verified.",
    "Exact visual margins, line wrapping, and rendered positions are not verified in Phase 2.",
    "Complex embedded objects (e.g., equations, vector drawings, or content controls) may not be fully represented as plain text.",
]


@dataclass(frozen=True)
class ExtractionResult:
    """Structured output returned by the Phase 2 DOCX extractor."""

    metadata: dict[str, Any]
    content: dict[str, Any]
    has_warnings: bool


def _format_dt(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _heading_level(style_name: str | None) -> int | None:
    if not style_name:
        return None
    lowered = style_name.strip().lower()
    if lowered.startswith("heading "):
        suffix = lowered.removeprefix("heading ").strip()
        if suffix.isdigit():
            return int(suffix)
    if lowered == "title":
        return 0
    return None


def _count_embedded_images(doc: Document) -> int:
    """Count embedded images via inline shapes and image relationships."""
    inline_count = len(doc.inline_shapes)
    rel_images = sum(
        1 for rel in doc.part.rels.values() if "image" in (rel.reltype or "").lower()
    )
    return max(inline_count, rel_images)


def _detect_unsupported_elements(doc: Document) -> list[str]:
    """Inspect document body XML for complex elements with limited plain-text support."""
    body = doc.element.body
    detected: list[str] = []
    checks = [
        (".//w:pict", "legacy VML drawings (w:pict)"),
        (".//w:sdt", "structured document tags / content controls (w:sdt)"),
        (".//m:oMath", "Office Math equations (m:oMath)"),
        (".//w:footnoteReference", "footnote references"),
        (".//w:endnoteReference", "endnote references"),
    ]
    for xpath_expr, label in checks:
        try:
            if body.xpath(xpath_expr):
                detected.append(label)
        except Exception:
            continue
    return detected


def extract_docx_content(
    *,
    raw_bytes: bytes,
    original_filename: str,
    file_size: int,
) -> ExtractionResult:
    """Extract metadata, paragraphs, headings, tables, and structural counts from DOCX bytes."""
    try:
        doc = Document(io.BytesIO(raw_bytes))
    except (PackageNotFoundError, zipfile.BadZipFile, ValueError, KeyError) as exc:
        raise ValueError(f"Unable to parse DOCX document: {exc}") from exc

    core = doc.core_properties
    metadata: dict[str, Any] = {
        "original_filename": original_filename,
        "file_size": file_size,
        "title": core.title or None,
        "author": core.author or None,
        "subject": core.subject or None,
        "created": _format_dt(core.created),
        "modified": _format_dt(core.modified),
        "last_modified_by": core.last_modified_by or None,
        "revision": core.revision,
    }

    paragraphs: list[dict[str, Any]] = []
    headings: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []
    ordered_blocks: list[dict[str, Any]] = []

    p_map = {p._element: p for p in doc.paragraphs}
    t_map = {t._element: t for t in doc.tables}

    p_idx = 0
    t_idx = 0
    order = 0
    current_section: str | None = None

    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph: Paragraph = p_map.get(child) or Paragraph(child, doc)
            raw_text = paragraph.text
            text = raw_text.strip()
            style_name = paragraph.style.name if paragraph.style is not None else None
            level = _heading_level(style_name)
            is_heading = level is not None and bool(text)
            if is_heading:
                current_section = text

            runs: list[dict[str, Any]] = []
            run_offset = 0
            for r_idx, run in enumerate(paragraph.runs):
                r_text = run.text or ""
                r_len = len(r_text)
                runs.append(
                    {
                        "run_index": r_idx,
                        "text": r_text,
                        "char_start": run_offset,
                        "char_end": run_offset + r_len,
                    }
                )
                run_offset += r_len

            paragraphs.append(
                {
                    "index": p_idx,
                    "text": text,
                    "raw_text": raw_text,
                    "style": style_name,
                    "is_heading": is_heading,
                    "heading_level": level,
                    "section": current_section,
                    "runs": runs,
                }
            )
            if is_heading:
                headings.append({"index": p_idx, "level": level, "text": text})
            ordered_blocks.append({"order": order, "block_type": "paragraph", "index": p_idx})
            p_idx += 1
            order += 1
        elif child.tag == qn("w:tbl"):
            table: Table = t_map.get(child) or Table(child, doc)
            rows = [
                [cell.text.strip() for cell in row.cells]
                for row in table.rows
            ]
            cells = [
                {
                    "row_index": r_i,
                    "col_index": c_i,
                    "text": cell.text.strip(),
                    "raw_text": cell.text,
                }
                for r_i, row in enumerate(table.rows)
                for c_i, cell in enumerate(row.cells)
            ]
            num_rows = len(rows)
            num_cols = max((len(r) for r in rows), default=0)
            tables.append(
                {
                    "index": t_idx,
                    "num_rows": num_rows,
                    "num_cols": num_cols,
                    "section": current_section,
                    "rows": rows,
                    "cells": cells,
                }
            )
            ordered_blocks.append({"order": order, "block_type": "table", "index": t_idx})
            t_idx += 1
            order += 1

    non_empty_paragraphs = sum(1 for p in paragraphs if p["text"])
    embedded_images = _count_embedded_images(doc)
    section_count = len(doc.sections)

    warnings: list[str] = []
    if not metadata["title"]:
        warnings.append("Document core metadata 'title' is missing.")
    if not metadata["author"]:
        warnings.append("Document core metadata 'author' is missing.")
    if non_empty_paragraphs == 0 and len(tables) == 0:
        warnings.append("Document contains no extractable paragraph or table text.")

    unsupported = _detect_unsupported_elements(doc)
    for item in unsupported:
        warnings.append(f"Detected {item}; full semantic handling is deferred to later phases.")

    content: dict[str, Any] = {
        "paragraphs": paragraphs,
        "headings": headings,
        "tables": tables,
        "ordered_blocks": ordered_blocks,
        "structure": {
            "paragraph_count": len(paragraphs),
            "non_empty_paragraph_count": non_empty_paragraphs,
            "heading_count": len(headings),
            "table_count": len(tables),
            "section_count": section_count,
            "embedded_image_count": embedded_images,
        },
        "warnings": warnings,
        "limitations": PHASE2_LIMITATIONS,
    }

    return ExtractionResult(
        metadata=metadata,
        content=content,
        has_warnings=len(warnings) > 0,
    )
