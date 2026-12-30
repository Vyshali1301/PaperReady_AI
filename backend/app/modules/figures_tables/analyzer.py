import io
import re
import zipfile
from typing import Any

from PIL import Image, UnidentifiedImageError

_NUM_TOKEN = r"(?:\d+(?:\.\d+)*|[A-Za-z]\.\d+|[IVXLCDM]+)"

_FIGURE_CAPTION_RE = re.compile(
    rf"^(?:Figure|Fig\.?)\s+({_NUM_TOKEN})(?:\s*[:.\-\u2013\u2014]\s*|\s+)(.*)$",
    re.IGNORECASE,
)
_UNNUMBERED_FIG_CAPTION_RE = re.compile(
    r"^(?:Figure|Fig\.?)\s*[:.\-\u2013\u2014]\s*(.+)$",
    re.IGNORECASE,
)
_TABLE_CAPTION_RE = re.compile(
    rf"^(?:Table|Tab\.?)\s+({_NUM_TOKEN})(?:\s*[:.\-\u2013\u2014]\s*|\s+)(.*)$",
    re.IGNORECASE,
)
_UNNUMBERED_TBL_CAPTION_RE = re.compile(
    r"^(?:Table|Tab\.?)\s*[:.\-\u2013\u2014]\s*(.+)$",
    re.IGNORECASE,
)

_FIG_REF_RE = re.compile(
    rf"\b(Figures?|Figs?\.?)\s+({_NUM_TOKEN}(?:\s*(?:[-–—,]|\band\b)\s*{_NUM_TOKEN})*)",
    re.IGNORECASE,
)
_TBL_REF_RE = re.compile(
    rf"\b(Tables?|Tabs?\.?)\s+({_NUM_TOKEN}(?:\s*(?:[-–—,]|\band\b)\s*{_NUM_TOKEN})*)",
    re.IGNORECASE,
)

_ROMAN_RE = re.compile(r"^[IVXLCDM]+$", re.IGNORECASE)


def _expand_number_list(expr: str) -> tuple[list[str], bool]:
    """Expand '1, 2', '1.1, 1.2', 'I, II', or '1-3'; return (numbers, is_ambiguous)."""
    numbers: list[str] = []
    ambiguous = False
    parts = re.split(r"\s*,\s*|\s+and\s+", expr.strip(), flags=re.IGNORECASE)
    for part in parts:
        part = part.strip().rstrip(".")
        if not part:
            continue
        range_match = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
        if range_match:
            start, end = int(range_match.group(1)), int(range_match.group(2))
            if start <= end and (end - start) <= 20:
                numbers.extend(str(n) for n in range(start, end + 1))
            else:
                ambiguous = True
        elif re.match(r"^(?:\d+(?:\.\d+)*|[A-Za-z]\.\d+)$", part):
            numbers.append(part)
        elif _ROMAN_RE.match(part):
            numbers.append(part.upper())
        else:
            ambiguous = True
    return numbers, ambiguous


def _extract_embedded_images_metadata(raw_docx_bytes: bytes | None) -> list[dict[str, Any]]:
    """Inspect word/media/* inside a DOCX archive with Pillow to read basic image metadata."""
    if not raw_docx_bytes:
        return []

    images: list[dict[str, Any]] = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw_docx_bytes), "r") as zf:
            media_entries = sorted(
                name for name in zf.namelist() if name.startswith("word/media/") and not name.endswith("/")
            )
            for idx, entry in enumerate(media_entries, start=1):
                img_bytes = zf.read(entry)
                meta: dict[str, Any] = {
                    "media_id": f"img-{idx}",
                    "archive_entry": entry.split("/")[-1],
                    "byte_size": len(img_bytes),
                    "format": None,
                    "width_px": None,
                    "height_px": None,
                    "mode": None,
                    "dpi": None,
                    "metadata_status": "extracted",
                }
                try:
                    with Image.open(io.BytesIO(img_bytes)) as im:
                        meta["format"] = im.format
                        meta["width_px"] = im.width
                        meta["height_px"] = im.height
                        meta["mode"] = im.mode
                        dpi = im.info.get("dpi")
                        if isinstance(dpi, tuple) and len(dpi) >= 2:
                            meta["dpi"] = [round(float(dpi[0]), 1), round(float(dpi[1]), 1)]
                except (UnidentifiedImageError, OSError):
                    meta["metadata_status"] = "unsupported_image_format"
                images.append(meta)
    except (zipfile.BadZipFile, OSError):
        return []

    return images


def analyze_figures_tables_and_crossrefs(
    extracted_content: dict[str, Any],
    *,
    raw_docx_bytes: bytes | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """
    Run Module C (Figure & Table Analysis) and Module D (Cross-Reference Verification).

    Returns (figures_tables_result, cross_reference_result, findings).
    """
    paragraphs: list[dict[str, Any]] = extracted_content.get("paragraphs", [])
    tables: list[dict[str, Any]] = extracted_content.get("tables", [])
    ordered_blocks: list[dict[str, Any]] = extracted_content.get("ordered_blocks", [])
    structure_info: dict[str, Any] = extracted_content.get("structure", {})
    phase2_warnings: list[str] = extracted_content.get("warnings", [])

    findings: list[dict[str, Any]] = []

    embedded_images = _extract_embedded_images_metadata(raw_docx_bytes)
    embedded_image_count = max(
        int(structure_info.get("embedded_image_count", 0)),
        len(embedded_images),
    )

    # Extract figure and table captions from paragraphs
    figure_captions: list[dict[str, Any]] = []
    table_captions: list[dict[str, Any]] = []
    caption_paragraph_indices: set[int] = set()

    for para in paragraphs:
        p_idx = para.get("index", 0)
        text = (para.get("text") or "").strip()
        if not text:
            continue

        fig_m = _FIGURE_CAPTION_RE.match(text)
        if fig_m:
            figure_captions.append(
                {
                    "figure_id": f"fig-{len(figure_captions) + 1}",
                    "number": fig_m.group(1),
                    "caption_text": fig_m.group(2).strip(),
                    "full_text": text,
                    "paragraph_index": p_idx,
                    "ambiguous": False,
                }
            )
            caption_paragraph_indices.add(p_idx)
            continue

        un_fig_m = _UNNUMBERED_FIG_CAPTION_RE.match(text)
        if un_fig_m:
            figure_captions.append(
                {
                    "figure_id": f"fig-{len(figure_captions) + 1}",
                    "number": None,
                    "caption_text": un_fig_m.group(1).strip(),
                    "full_text": text,
                    "paragraph_index": p_idx,
                    "ambiguous": True,
                }
            )
            caption_paragraph_indices.add(p_idx)
            continue

        tbl_m = _TABLE_CAPTION_RE.match(text)
        if tbl_m:
            table_captions.append(
                {
                    "table_id": f"tbl-{len(table_captions) + 1}",
                    "number": tbl_m.group(1),
                    "caption_text": tbl_m.group(2).strip(),
                    "full_text": text,
                    "paragraph_index": p_idx,
                    "ambiguous": False,
                }
            )
            caption_paragraph_indices.add(p_idx)
            continue

        un_tbl_m = _UNNUMBERED_TBL_CAPTION_RE.match(text)
        if un_tbl_m:
            table_captions.append(
                {
                    "table_id": f"tbl-{len(table_captions) + 1}",
                    "number": None,
                    "caption_text": un_tbl_m.group(1).strip(),
                    "full_text": text,
                    "paragraph_index": p_idx,
                    "ambiguous": True,
                }
            )
            caption_paragraph_indices.add(p_idx)

    # Analyze tables in document order
    analyzed_tables: list[dict[str, Any]] = []
    empty_or_unusual_tables: list[str] = []
    for t_idx, tbl in enumerate(tables):
        rows = tbl.get("rows", [])
        num_rows = int(tbl.get("num_rows", len(rows)))
        num_cols = int(tbl.get("num_cols", 0))
        all_empty = all(not cell.strip() for row in rows for cell in row)
        is_unusual = num_rows == 0 or num_cols == 0 or all_empty

        # Match nearest preceding or following table caption via ordered_blocks
        matched_cap = table_captions[t_idx] if t_idx < len(table_captions) else None
        stable_id = f"tbl-{t_idx + 1}"
        if is_unusual:
            empty_or_unusual_tables.append(stable_id)

        analyzed_tables.append(
            {
                "table_id": stable_id,
                "index": tbl.get("index", t_idx),
                "number": matched_cap["number"] if matched_cap else None,
                "caption": matched_cap["full_text"] if matched_cap else None,
                "num_rows": num_rows,
                "num_cols": num_cols,
                "is_empty_or_unusual": is_unusual,
                "rows": rows,
            }
        )

    # Duplicate numbering checks
    fig_num_counts: dict[str, int] = {}
    for fc in figure_captions:
        if fc["number"] is not None:
            fig_num_counts[fc["number"]] = fig_num_counts.get(fc["number"], 0) + 1
    duplicate_figure_numbers = [n for n, c in fig_num_counts.items() if c > 1]

    tbl_num_counts: dict[str, int] = {}
    for tc in table_captions:
        if tc["number"] is not None:
            tbl_num_counts[tc["number"]] = tbl_num_counts.get(tc["number"], 0) + 1
    duplicate_table_numbers = [n for n, c in tbl_num_counts.items() if c > 1]

    # Module C findings
    if embedded_image_count > len(figure_captions):
        findings.append(
            {
                "module_name": "figures_tables",
                "finding_id": "fig-missing-captions",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Detected {embedded_image_count} embedded image(s) but only {len(figure_captions)} figure caption(s).",
                "detailed_explanation": "One or more embedded images do not have a matching 'Figure N:' caption paragraph.",
                "evidence": [f"embedded_images={embedded_image_count}", f"figure_captions={len(figure_captions)}"],
                "location": "Figures",
                "confidence": "medium",
                "limitations": "Captions placed inside floating text boxes or grouped shapes may not be extracted.",
                "suggested_action": "Ensure every figure has a clear numbered caption (e.g., 'Figure 1: ...').",
            }
        )

    if len(tables) > len(table_captions):
        tbl_evidence = [f"tables={len(tables)}", f"table_captions={len(table_captions)}"]
        for t in tables:
            first_cell = next(
                (c.get("text", "").strip() for c in (t.get("cells") or []) if (c.get("text") or "").strip()),
                None,
            )
            if first_cell:
                tbl_evidence.insert(0, first_cell)
                break
        findings.append(
            {
                "module_name": "figures_tables",
                "finding_id": "tbl-missing-captions",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Detected {len(tables)} table(s) but only {len(table_captions)} table caption(s).",
                "detailed_explanation": "One or more tables lack an identifiable 'Table N:' caption paragraph.",
                "evidence": tbl_evidence,
                "location": "Tables",
                "confidence": "medium",
                "limitations": "Captions placed inside table header rows are not treated as separate caption paragraphs.",
                "suggested_action": "Add a numbered caption above each table (e.g., 'Table 1: ...' or 'TABLE I: ...').",
            }
        )

    if empty_or_unusual_tables:
        findings.append(
            {
                "module_name": "figures_tables",
                "finding_id": "tbl-empty-or-unusual",
                "status": "WARNING",
                "severity": "low",
                "short_description": f"Empty or unusually structured table(s): {', '.join(empty_or_unusual_tables)}.",
                "detailed_explanation": "One or more tables have zero rows, zero columns, or all empty cells.",
                "evidence": empty_or_unusual_tables,
                "location": ", ".join(empty_or_unusual_tables),
                "confidence": "high",
                "limitations": "Layout tables used for formatting will also appear here.",
                "suggested_action": "Verify whether the flagged tables are intentional or incomplete.",
            }
        )

    if duplicate_figure_numbers:
        findings.append(
            {
                "module_name": "figures_tables",
                "finding_id": "fig-duplicate-numbering",
                "status": "ISSUE",
                "severity": "high",
                "short_description": f"Duplicate figure number(s): {', '.join(duplicate_figure_numbers)}.",
                "detailed_explanation": "Multiple figure captions share the same figure number.",
                "evidence": [fc["full_text"] for fc in figure_captions if fc["number"] in duplicate_figure_numbers],
                "location": "Figure captions",
                "confidence": "high",
                "limitations": None,
                "suggested_action": "Renumber figures sequentially so each figure has a unique number.",
            }
        )

    if duplicate_table_numbers:
        findings.append(
            {
                "module_name": "figures_tables",
                "finding_id": "tbl-duplicate-numbering",
                "status": "ISSUE",
                "severity": "high",
                "short_description": f"Duplicate table number(s): {', '.join(duplicate_table_numbers)}.",
                "detailed_explanation": "Multiple table captions share the same table number.",
                "evidence": [tc["full_text"] for tc in table_captions if tc["number"] in duplicate_table_numbers],
                "location": "Table captions",
                "confidence": "high",
                "limitations": None,
                "suggested_action": "Renumber tables sequentially so each table has a unique number.",
            }
        )

    unsupported_fig_warnings = [w for w in phase2_warnings if "w:pict" in w or "m:oMath" in w]
    if unsupported_fig_warnings:
        findings.append(
            {
                "module_name": "figures_tables",
                "finding_id": "fig-unsupported-objects",
                "status": "UNKNOWN",
                "severity": "info",
                "short_description": "Unsupported embedded objects detected in manuscript XML.",
                "detailed_explanation": "; ".join(unsupported_fig_warnings),
                "evidence": unsupported_fig_warnings,
                "location": "Document XML",
                "confidence": "high",
                "limitations": "Legacy VML drawings and Office Math objects are not visually rendered or parsed in Phase 3.",
                "suggested_action": "Convert legacy drawings to standard embedded PNG/SVG/JPEG images if needed.",
            }
        )

    # Module D: Cross-Reference Verification
    fig_numbers_set = {fc["number"] for fc in figure_captions if fc["number"] is not None}
    tbl_numbers_set = {tc["number"] for tc in table_captions if tc["number"] is not None}

    references: list[dict[str, Any]] = []
    referenced_fig_nums: set[str] = set()
    referenced_tbl_nums: set[str] = set()
    in_references_section = False

    for para in paragraphs:
        p_idx = para.get("index", 0)
        text = (para.get("text") or "").strip()
        if not text:
            continue

        section_name = str(para.get("section") or "").strip().lower()
        is_heading = bool(para.get("is_heading")) or str(para.get("style") or "").lower().startswith("heading")
        if re.match(r"^(?:\d+(?:\.\d+)*\.?\s+)?(references|bibliography|works\s+cited)\s*:?$", text, re.IGNORECASE):
            in_references_section = True
            continue
        if is_heading and in_references_section and re.match(r"^(?:appendix|acknowledg(?:e)?ments?)\b", text, re.IGNORECASE):
            in_references_section = False
        if in_references_section or section_name in {"references", "bibliography", "works cited"}:
            continue

        if p_idx in caption_paragraph_indices:
            continue

        for match in _FIG_REF_RE.finditer(text):
            raw_ref = match.group(0)
            nums, ambiguous = _expand_number_list(match.group(2))
            if ambiguous or not nums:
                status = "WARNING"
                reason = "Ambiguous or unsupported figure reference format."
            else:
                missing = [n for n in nums if n not in fig_numbers_set]
                referenced_fig_nums.update(nums)
                if not fig_numbers_set and embedded_image_count > 0:
                    status = "UNKNOWN"
                    reason = "Embedded images exist, but no numbered figure captions were detected to verify against."
                elif missing:
                    status = "ISSUE"
                    reason = f"Referenced figure(s) {', '.join(missing)} not found in extracted figure captions."
                elif any(n in duplicate_figure_numbers for n in nums):
                    status = "ISSUE"
                    reason = "Referenced figure number is duplicated in captions."
                else:
                    status = "PASS"
                    reason = "Matched to extracted figure caption."

            references.append(
                {
                    "target_type": "figure",
                    "raw_text": raw_ref,
                    "target_numbers": nums,
                    "paragraph_index": p_idx,
                    "status": status,
                    "reason": reason,
                }
            )

        for match in _TBL_REF_RE.finditer(text):
            raw_ref = match.group(0)
            nums, ambiguous = _expand_number_list(match.group(2))
            if ambiguous or not nums:
                status = "WARNING"
                reason = "Ambiguous or unsupported table reference format."
            else:
                missing = [n for n in nums if n not in tbl_numbers_set]
                referenced_tbl_nums.update(nums)
                if not tbl_numbers_set and len(tables) > 0:
                    status = "UNKNOWN"
                    reason = "Tables exist, but no numbered table captions were detected to verify against."
                elif missing:
                    status = "ISSUE"
                    reason = f"Referenced table(s) {', '.join(missing)} not found in extracted table captions."
                elif any(n in duplicate_table_numbers for n in nums):
                    status = "ISSUE"
                    reason = "Referenced table number is duplicated in captions."
                else:
                    status = "PASS"
                    reason = "Matched to extracted table caption."

            references.append(
                {
                    "target_type": "table",
                    "raw_text": raw_ref,
                    "target_numbers": nums,
                    "paragraph_index": p_idx,
                    "status": status,
                    "reason": reason,
                }
            )

    unreferenced_figures = sorted(fig_numbers_set - referenced_fig_nums)
    unreferenced_tables = sorted(tbl_numbers_set - referenced_tbl_nums)

    missing_refs = [r for r in references if r["status"] == "ISSUE"]
    ambiguous_refs = [r for r in references if r["status"] == "WARNING"]
    unknown_refs = [r for r in references if r["status"] == "UNKNOWN"]
    passed_refs = [r for r in references if r["status"] == "PASS"]

    if passed_refs and not missing_refs and not unreferenced_figures and not unreferenced_tables:
        findings.append(
            {
                "module_name": "cross_references",
                "finding_id": "xref-all-matched",
                "status": "PASS",
                "severity": "info",
                "short_description": f"All {len(passed_refs)} figure/table cross-reference(s) matched extracted targets.",
                "detailed_explanation": "Every detected in-text figure and table callout matched a unique extracted caption.",
                "evidence": [r["raw_text"] for r in passed_refs[:10]],
                "location": "Body text",
                "confidence": "high",
                "limitations": "Cross-reference matching relies on numbered captions.",
                "suggested_action": None,
            }
        )

    if missing_refs:
        findings.append(
            {
                "module_name": "cross_references",
                "finding_id": "xref-missing-targets",
                "status": "ISSUE",
                "severity": "high",
                "short_description": f"Detected {len(missing_refs)} cross-reference(s) with missing or duplicate target(s).",
                "detailed_explanation": "; ".join(f"{r['raw_text']} (para {r['paragraph_index']}): {r['reason']}" for r in missing_refs[:5]),
                "evidence": [r["raw_text"] for r in missing_refs],
                "location": ", ".join(f"paragraph {r['paragraph_index']}" for r in missing_refs[:5]),
                "confidence": "high",
                "limitations": "Captions inside floating text boxes may not be extracted.",
                "suggested_action": "Verify that every referenced Figure/Table number exists and is uniquely numbered.",
            }
        )

    if unreferenced_figures:
        unref_fig_evidence = [
            fc["full_text"]
            for fc in figure_captions
            if fc["number"] in unreferenced_figures
        ] or [f"Figure {n}" for n in unreferenced_figures]
        findings.append(
            {
                "module_name": "cross_references",
                "finding_id": "xref-unreferenced-figures",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Unreferenced figure(s): {', '.join(unreferenced_figures)}.",
                "detailed_explanation": "Extracted figure caption(s) were never cited in the body text.",
                "evidence": unref_fig_evidence,
                "location": "Figure captions",
                "confidence": "high",
                "limitations": "Indirect mentions without numbers (e.g., 'the figure above') are not matched.",
                "suggested_action": "Reference every figure explicitly in the manuscript text (e.g., 'Fig. 1.1 shows...').",
            }
        )

    if unreferenced_tables:
        unref_tbl_evidence = [
            tc["full_text"]
            for tc in table_captions
            if tc["number"] in unreferenced_tables
        ] or [f"Table {n}" for n in unreferenced_tables]
        findings.append(
            {
                "module_name": "cross_references",
                "finding_id": "xref-unreferenced-tables",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Unreferenced table(s): {', '.join(unreferenced_tables)}.",
                "detailed_explanation": "Extracted table caption(s) were never cited in the body text.",
                "evidence": unref_tbl_evidence,
                "location": "Table captions",
                "confidence": "high",
                "limitations": "Indirect mentions without numbers (e.g., 'the table below') are not matched.",
                "suggested_action": "Reference every table explicitly in the manuscript text.",
            }
        )

    if ambiguous_refs:
        findings.append(
            {
                "module_name": "cross_references",
                "finding_id": "xref-ambiguous-references",
                "status": "WARNING",
                "severity": "low",
                "short_description": f"Detected {len(ambiguous_refs)} ambiguous figure/table reference(s).",
                "detailed_explanation": "Reference format could not be cleanly expanded into target numbers.",
                "evidence": [r["raw_text"] for r in ambiguous_refs],
                "location": ", ".join(f"paragraph {r['paragraph_index']}" for r in ambiguous_refs[:5]),
                "confidence": "medium",
                "limitations": None,
                "suggested_action": "Use explicit numbers (e.g., 'Figure 1', 'Table 2').",
            }
        )

    if unknown_refs:
        findings.append(
            {
                "module_name": "cross_references",
                "finding_id": "xref-unknown-targets",
                "status": "UNKNOWN",
                "severity": "info",
                "short_description": f"{len(unknown_refs)} cross-reference(s) could not be verified due to missing numbered captions.",
                "detailed_explanation": "Figures or tables exist in the document without numbered captions.",
                "evidence": [r["raw_text"] for r in unknown_refs[:5]],
                "location": "Body text",
                "confidence": "low",
                "limitations": "Cannot match callouts without numbered captions.",
                "suggested_action": "Add numbered captions to figures and tables.",
            }
        )

    figures_tables_result = {
        "embedded_images": embedded_images,
        "embedded_image_count": embedded_image_count,
        "figure_captions": figure_captions,
        "tables": analyzed_tables,
        "table_captions": table_captions,
        "duplicate_figure_numbers": duplicate_figure_numbers,
        "duplicate_table_numbers": duplicate_table_numbers,
        "empty_or_unusual_tables": empty_or_unusual_tables,
        "document_order_count": len(ordered_blocks),
    }

    cross_reference_result = {
        "references": references,
        "unreferenced_figures": unreferenced_figures,
        "unreferenced_tables": unreferenced_tables,
        "summary": {
            "total_references": len(references),
            "passed": len(passed_refs),
            "warnings": len(ambiguous_refs),
            "issues": len(missing_refs),
            "unknown": len(unknown_refs),
        },
    }

    return figures_tables_result, cross_reference_result, findings
