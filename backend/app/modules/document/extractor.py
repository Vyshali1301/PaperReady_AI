from collections import Counter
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

from app.modules.document.ooxml_compat import OoxmlPackageError, prepare_docx_for_processing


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
        pkg = prepare_docx_for_processing(raw_bytes)
        doc = Document(io.BytesIO(pkg.raw_bytes))
    except (OoxmlPackageError, PackageNotFoundError, zipfile.BadZipFile, ValueError, KeyError) as exc:
        raise ValueError(f"Unable to parse DOCX document: {exc}") from exc

    core = doc.core_properties
    metadata: dict[str, Any] = {
        "original_filename": original_filename,
        "file_size": file_size,
        "ooxml_format": pkg.ooxml_format.value,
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

    # Extract document-level formatting profile for Phase C compliance checks
    emu_per_inch = 914400.0
    twips_per_inch = 1440.0
    page_size_label: str | None = None
    width_in: float | None = None
    height_in: float | None = None
    margins_in: dict[str, float | None] | None = None
    col_count = 1
    col_spacing_in: float | None = None
    if doc.sections:
        sec0 = doc.sections[0]
        if sec0.page_width is not None and sec0.page_height is not None:
            width_in = round(float(sec0.page_width) / emu_per_inch, 2)
            height_in = round(float(sec0.page_height) / emu_per_inch, 2)
            if abs(width_in - 8.5) <= 0.15 and abs(height_in - 11.0) <= 0.15:
                page_size_label = "US Letter"
            elif abs(width_in - 8.27) <= 0.15 and abs(height_in - 11.69) <= 0.15:
                page_size_label = "A4"
            else:
                page_size_label = f"{width_in}x{height_in} in"
        margins_in = {
            "top_in": round(float(sec0.top_margin) / emu_per_inch, 2) if sec0.top_margin is not None else None,
            "bottom_in": round(float(sec0.bottom_margin) / emu_per_inch, 2) if sec0.bottom_margin is not None else None,
            "left_in": round(float(sec0.left_margin) / emu_per_inch, 2) if sec0.left_margin is not None else None,
            "right_in": round(float(sec0.right_margin) / emu_per_inch, 2) if sec0.right_margin is not None else None,
        }
        cols_el = sec0._sectPr.find(qn("w:cols"))
        if cols_el is not None:
            num_attr = cols_el.get(qn("w:num"))
            if num_attr and num_attr.isdigit():
                col_count = int(num_attr)
            space_attr = cols_el.get(qn("w:space"))
            if space_attr and space_attr.isdigit():
                col_spacing_in = round(int(space_attr) / twips_per_inch, 2)

    font_family_counts: Counter[str] = Counter()
    font_size_counts: Counter[float] = Counter()
    normal_style = doc.styles["Normal"] if "Normal" in doc.styles else None
    default_font_name = normal_style.font.name if (normal_style and normal_style.font) else None
    default_font_size = (
        round(float(normal_style.font.size.pt), 1)
        if (normal_style and normal_style.font and normal_style.font.size is not None)
        else None
    )
    line_spacing_val: float | None = None
    space_before_pt: float | None = None
    space_after_pt: float | None = None
    if normal_style and normal_style.paragraph_format:
        if isinstance(normal_style.paragraph_format.line_spacing, (int, float)):
            line_spacing_val = round(float(normal_style.paragraph_format.line_spacing), 2)
        if normal_style.paragraph_format.space_before is not None:
            space_before_pt = round(float(normal_style.paragraph_format.space_before.pt), 1)
        if normal_style.paragraph_format.space_after is not None:
            space_after_pt = round(float(normal_style.paragraph_format.space_after.pt), 1)

    for p_obj in doc.paragraphs:
        if not (p_obj.text or "").strip():
            continue
        if line_spacing_val is None and p_obj.paragraph_format and isinstance(p_obj.paragraph_format.line_spacing, (int, float)):
            line_spacing_val = round(float(p_obj.paragraph_format.line_spacing), 2)
        if space_before_pt is None and p_obj.paragraph_format and p_obj.paragraph_format.space_before is not None:
            space_before_pt = round(float(p_obj.paragraph_format.space_before.pt), 1)
        if space_after_pt is None and p_obj.paragraph_format and p_obj.paragraph_format.space_after is not None:
            space_after_pt = round(float(p_obj.paragraph_format.space_after.pt), 1)
        for r_obj in p_obj.runs:
            if not (r_obj.text or "").strip():
                continue
            rf_name = r_obj.font.name or default_font_name
            rf_size = round(float(r_obj.font.size.pt), 1) if r_obj.font.size is not None else default_font_size
            if rf_name:
                font_family_counts[rf_name] += len(r_obj.text)
            if rf_size is not None:
                font_size_counts[rf_size] += len(r_obj.text)

    if not font_family_counts and default_font_name:
        font_family_counts[default_font_name] = 1
    if not font_size_counts and default_font_size is not None:
        font_size_counts[default_font_size] = 1

    try:
        equation_count = len(doc.element.body.xpath(".//m:oMath"))
    except Exception:
        equation_count = 0

    # Double-blind anonymization signals: headers, footers, revision/comment authors, pre-abstract affiliation/email lines
    header_footer_texts: list[str] = []
    for sec in doc.sections:
        for hf in (sec.header, sec.footer):
            if hf is not None:
                for hp in hf.paragraphs:
                    ht = (hp.text or "").strip()
                    if ht and ht not in header_footer_texts:
                        header_footer_texts.append(ht[:200])

    xml_comment_authors: list[str] = []
    try:
        for attr_val in doc.element.body.xpath(".//@w:author"):
            av = str(attr_val).strip()
            if av and av not in xml_comment_authors:
                xml_comment_authors.append(av)
    except Exception:
        pass

    visible_author_cues: list[str] = []
    for p_item in paragraphs[:12]:
        pt = (p_item.get("text") or "").strip()
        if not pt:
            continue
        low = pt.lower()
        if low.startswith("abstract") or low.startswith("introduction"):
            break
        if (
            "@" in pt
            or any(kw in low for kw in ("university", "institute", "college", "department of", "orcid", "faculty of"))
        ):
            visible_author_cues.append(pt[:200])

    anonymization_signals: dict[str, Any] = {
        "header_footer_texts": header_footer_texts[:10],
        "xml_comment_authors": xml_comment_authors[:10],
        "visible_author_cues": visible_author_cues[:6],
    }

    formatting_profile: dict[str, Any] = {
        "source_format": "docx",
        "page_size": page_size_label,
        "width_in": width_in,
        "height_in": height_in,
        "margins_in": margins_in,
        "margins_verifiable": margins_in is not None and any(v is not None for v in margins_in.values()),
        "column_count": col_count,
        "column_layout": "double-column" if col_count >= 2 else "single-column",
        "column_spacing_in": col_spacing_in,
        "dominant_font_family": font_family_counts.most_common(1)[0][0] if font_family_counts else None,
        "dominant_font_size_pt": font_size_counts.most_common(1)[0][0] if font_size_counts else None,
        "font_families": [k for k, _ in font_family_counts.most_common(5)],
        "font_sizes_pt": [k for k, _ in font_size_counts.most_common(5)],
        "line_spacing": line_spacing_val,
        "line_spacing_verifiable": line_spacing_val is not None,
        "paragraph_spacing_pt": (
            {"before_pt": space_before_pt, "after_pt": space_after_pt}
            if (space_before_pt is not None or space_after_pt is not None)
            else None
        ),
        "page_count": None,
        "page_count_verifiable": False,
        "equation_count": equation_count,
    }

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
        "formatting_profile": formatting_profile,
        "anonymization_signals": anonymization_signals,
        "warnings": warnings,
        "limitations": PHASE2_LIMITATIONS,
    }

    return ExtractionResult(
        metadata=metadata,
        content=content,
        has_warnings=len(warnings) > 0,
    )
