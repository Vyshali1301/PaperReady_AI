import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
from typing import Any
import zipfile

from docx import Document
from docx.opc.constants import CONTENT_TYPE as CT, RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml.ns import qn
from lxml import etree

from app.models.annotation import AnnotationStatus
from app.modules.document.ooxml_compat import prepare_docx_for_processing

SEVERITY_HIGHLIGHT_MAP: dict[str, str] = {
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "info": "cyan",
}

FUZZY_ANNOTATION_MIN_CONFIDENCE = 0.78


@dataclass(frozen=True)
class AnnotationInput:
    """Normalized finding + anchor input for DOCX annotation."""

    anchor_id: str | None
    finding_id: str
    analysis_module: str
    title: str
    explanation: str
    evidence: str | None
    suggested_action: str | None
    severity: str
    finding_status: str
    matching_method: str
    matching_confidence: float
    paragraph_index: int | None
    table_index: int | None
    table_row_index: int | None
    table_col_index: int | None
    char_start: int | None
    char_end: int | None
    exact_excerpt: str | None
    page_number: int | None = None
    block_index: int | None = None
    bbox: list[float] | None = None


@dataclass(frozen=True)
class AnnotationOutcome:
    """Result record for one attempted annotation."""

    anchor_id: str | None
    finding_id: str
    analysis_module: str
    annotation_type: str
    annotation_status: str
    exact_excerpt: str | None
    comment_text: str | None
    highlight_color: str | None
    severity: str
    match_method: str
    confidence: float
    reason: str | None
    page_number: int | None = None
    bbox: list[float] | None = None


@dataclass(frozen=True)
class DocxAnnotationResult:
    """Validated generated DOCX bytes plus per-finding outcomes."""

    docx_bytes: bytes
    file_size: int
    file_hash: str
    applied_count: int
    skipped_count: int
    outcomes: list[AnnotationOutcome]


def build_reviewer_comment_text(item: AnnotationInput) -> str:
    """Format a structured reviewer comment strictly from real finding data."""
    parts = [
        f"[{item.finding_status} | severity={item.severity}] {item.title}",
        f"Module: {item.analysis_module}",
        f"Finding ID: {item.finding_id}",
        f"Explanation: {item.explanation}",
    ]
    if item.evidence:
        parts.append(f"Evidence: {item.evidence}")
    if item.suggested_action:
        parts.append(f"Suggested Correction: {item.suggested_action}")
    return "\n".join(parts)


def _get_or_create_comments_root(doc: Document) -> tuple[Part, etree._Element, int]:
    """Retrieve existing word/comments.xml or create a valid OOXML comments part."""
    try:
        comments_part = doc.part.part_related_by(RT.COMMENTS)
        root = etree.fromstring(comments_part.blob)
        existing_ids = [
            int(c.get(qn("w:id"), 0))
            for c in root.findall(qn("w:comment"))
            if str(c.get(qn("w:id"), "")).isdigit()
        ]
        next_id = (max(existing_ids) + 1) if existing_ids else 1
        return comments_part, root, next_id
    except KeyError:
        ns_w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        root = etree.Element(qn("w:comments"), nsmap={"w": ns_w})
        blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        comments_part = Part(
            PackURI("/word/comments.xml"),
            CT.WML_COMMENTS,
            blob,
            doc.part.package,
        )
        doc.part.relate_to(comments_part, RT.COMMENTS)
        return comments_part, root, 1


def _append_comment_element(
    comments_root: etree._Element,
    *,
    comment_id: int,
    comment_text: str,
    created_iso: str,
) -> None:
    comment_el = etree.SubElement(comments_root, qn("w:comment"))
    comment_el.set(qn("w:id"), str(comment_id))
    comment_el.set(qn("w:author"), "PaperReady AI")
    comment_el.set(qn("w:date"), created_iso)
    comment_el.set(qn("w:initials"), "PR")

    for line in comment_text.splitlines():
        p_el = etree.SubElement(comment_el, qn("w:p"))
        r_el = etree.SubElement(p_el, qn("w:r"))
        t_el = etree.SubElement(r_el, qn("w:t"))
        t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t_el.text = line


def _run_text(r_el: etree._Element) -> str:
    return "".join(t.text or "" for t in r_el.findall(qn("w:t")))


def _make_split_run(template_r: etree._Element, text: str, highlight_color: str | None) -> etree._Element:
    new_r = etree.Element(qn("w:r"))
    orig_rpr = template_r.find(qn("w:rPr"))
    if orig_rpr is not None:
        rpr = copy.deepcopy(orig_rpr)
        new_r.append(rpr)
    elif highlight_color is not None:
        rpr = etree.SubElement(new_r, qn("w:rPr"))
    else:
        rpr = None

    if highlight_color is not None and rpr is not None:
        for existing_hl in rpr.findall(qn("w:highlight")):
            rpr.remove(existing_hl)
        hl = etree.SubElement(rpr, qn("w:highlight"))
        hl.set(qn("w:val"), highlight_color)

    t_el = etree.SubElement(new_r, qn("w:t"))
    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_el.text = text
    return new_r


def _apply_spans_to_paragraph(
    p_el: etree._Element,
    spans: list[tuple[int, int, int, str]],
) -> bool:
    """
    Split runs cleanly at span boundaries, apply w:highlight, and wrap each span
    with w:commentRangeStart, w:commentRangeEnd, and w:commentReference.
    `spans` must be sorted and non-overlapping: [(char_start, char_end, comment_id, color)].
    """
    runs = [child for child in p_el if child.tag == qn("w:r")]
    if not runs:
        return False

    # Build character intervals for each existing w:r
    run_entries: list[tuple[etree._Element, int, int, str]] = []
    cursor = 0
    for r_el in runs:
        txt = _run_text(r_el)
        r_len = len(txt)
        run_entries.append((r_el, cursor, cursor + r_len, txt))
        cursor += r_len

    total_len = cursor
    for s_start, s_end, _, _ in spans:
        if s_start < 0 or s_end > total_len or s_start >= s_end:
            return False

    # Collect all cut points per run and replace each intersected run with split pieces
    boundaries = sorted({pt for s_start, s_end, _, _ in spans for pt in (s_start, s_end)})

    # Map comment_id -> list of highlighted run elements
    span_runs: dict[int, list[etree._Element]] = {cid: [] for _, _, cid, _ in spans}

    for r_el, r_start, r_end, txt in run_entries:
        if r_start == r_end:
            continue
        cuts = [r_start] + [b for b in boundaries if r_start < b < r_end] + [r_end]
        if len(cuts) == 2:
            # Check if whole run falls inside one span
            matched_span = next(
                ((cid, col) for s_start, s_end, cid, col in spans if r_start >= s_start and r_end <= s_end),
                None,
            )
            if matched_span is None:
                continue
            cid, col = matched_span
            replacement = _make_split_run(r_el, txt, col)
            p_el.replace(r_el, replacement)
            span_runs[cid].append(replacement)
            continue

        # Split run into multiple pieces
        parent_idx = list(p_el).index(r_el)
        p_el.remove(r_el)
        insert_pos = parent_idx
        for i in range(len(cuts) - 1):
            p_start, p_end = cuts[i], cuts[i + 1]
            piece_txt = txt[p_start - r_start : p_end - r_start]
            matched_span = next(
                ((cid, col) for s_start, s_end, cid, col in spans if p_start >= s_start and p_end <= s_end),
                None,
            )
            col = matched_span[1] if matched_span else None
            piece_r = _make_split_run(r_el, piece_txt, col)
            p_el.insert(insert_pos, piece_r)
            insert_pos += 1
            if matched_span is not None:
                span_runs[matched_span[0]].append(piece_r)

    # Insert comment range markers around the highlighted runs for each span
    for _, _, cid, _ in spans:
        target_runs = span_runs.get(cid, [])
        if not target_runs:
            return False
        first_r = target_runs[0]
        last_r = target_runs[-1]

        crs = etree.Element(qn("w:commentRangeStart"))
        crs.set(qn("w:id"), str(cid))
        first_idx = list(p_el).index(first_r)
        p_el.insert(first_idx, crs)

        cre = etree.Element(qn("w:commentRangeEnd"))
        cre.set(qn("w:id"), str(cid))
        ref_r = etree.Element(qn("w:r"))
        cref = etree.SubElement(ref_r, qn("w:commentReference"))
        cref.set(qn("w:id"), str(cid))

        last_idx = list(p_el).index(last_r)
        p_el.insert(last_idx + 1, cre)
        p_el.insert(last_idx + 2, ref_r)

    return True


def _validate_generated_docx(docx_bytes: bytes) -> None:
    """Independently reopen generated DOCX and verify Word comments XML & ZIP parts."""
    buf = io.BytesIO(docx_bytes)
    Document(buf)  # Must parse cleanly without raising
    buf.seek(0)
    with zipfile.ZipFile(buf, "r") as zf:
        names = set(zf.namelist())
        if "word/document.xml" not in names or "[Content_Types].xml" not in names:
            raise ValueError("Generated DOCX is missing core OOXML entries.")
        if "word/comments.xml" not in names or "word/_rels/document.xml.rels" not in names:
            raise ValueError("Generated DOCX is missing required comments.xml or relationship parts.")


def generate_annotated_docx(
    original_docx_bytes: bytes,
    items: list[AnnotationInput],
) -> DocxAnnotationResult:
    """
    Generate a separate reviewed DOCX with Word highlights and comments.
    Never modifies `original_docx_bytes`.
    """
    pkg = prepare_docx_for_processing(original_docx_bytes)
    doc = Document(io.BytesIO(pkg.raw_bytes))
    comments_part, comments_root, next_cid = _get_or_create_comments_root(doc)
    created_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    outcomes_by_idx: dict[int, AnnotationOutcome] = {}
    grouped_candidates: dict[tuple[Any, ...], list[tuple[int, AnnotationInput]]] = {}

    for idx, item in enumerate(items):
        if item.matching_method in ("UNANCHORED", "SECTION_ONLY"):
            outcomes_by_idx[idx] = AnnotationOutcome(
                anchor_id=item.anchor_id,
                finding_id=item.finding_id,
                analysis_module=item.analysis_module,
                annotation_type="report_only",
                annotation_status=AnnotationStatus.SKIPPED_UNANCHORED.value,
                exact_excerpt=item.exact_excerpt,
                comment_text=None,
                highlight_color=None,
                severity=item.severity,
                match_method=item.matching_method,
                confidence=item.matching_confidence,
                reason=f"Anchor method '{item.matching_method}' is report-only and cannot be safely highlighted.",
            )
            continue

        if item.matching_method == "FUZZY" and item.matching_confidence < FUZZY_ANNOTATION_MIN_CONFIDENCE:
            outcomes_by_idx[idx] = AnnotationOutcome(
                anchor_id=item.anchor_id,
                finding_id=item.finding_id,
                analysis_module=item.analysis_module,
                annotation_type="report_only",
                annotation_status=AnnotationStatus.SKIPPED_AMBIGUOUS.value,
                exact_excerpt=item.exact_excerpt,
                comment_text=None,
                highlight_color=None,
                severity=item.severity,
                match_method=item.matching_method,
                confidence=item.matching_confidence,
                reason="Fuzzy match confidence below conservative annotation threshold.",
            )
            continue

        if item.char_start is None or item.char_end is None or item.char_start >= item.char_end:
            outcomes_by_idx[idx] = AnnotationOutcome(
                anchor_id=item.anchor_id,
                finding_id=item.finding_id,
                analysis_module=item.analysis_module,
                annotation_type="report_only",
                annotation_status=AnnotationStatus.SKIPPED_UNANCHORED.value,
                exact_excerpt=item.exact_excerpt,
                comment_text=None,
                highlight_color=None,
                severity=item.severity,
                match_method=item.matching_method,
                confidence=item.matching_confidence,
                reason="Anchor lacks valid character offsets.",
            )
            continue

        if item.paragraph_index is not None:
            key: tuple[Any, ...] = ("p", item.paragraph_index)
        elif (
            item.table_index is not None
            and item.table_row_index is not None
            and item.table_col_index is not None
        ):
            key = ("tbl", item.table_index, item.table_row_index, item.table_col_index)
        else:
            outcomes_by_idx[idx] = AnnotationOutcome(
                anchor_id=item.anchor_id,
                finding_id=item.finding_id,
                analysis_module=item.analysis_module,
                annotation_type="report_only",
                annotation_status=AnnotationStatus.SKIPPED_UNSUPPORTED.value,
                exact_excerpt=item.exact_excerpt,
                comment_text=None,
                highlight_color=None,
                severity=item.severity,
                match_method=item.matching_method,
                confidence=item.matching_confidence,
                reason="Anchor target is neither a paragraph nor a table cell.",
            )
            continue

        grouped_candidates.setdefault(key, []).append((idx, item))

    applied_count = 0
    for target_key, group in grouped_candidates.items():
        # Resolve target w:p element and paragraph-relative spans
        p_elem: etree._Element | None = None
        para_offset_shift = 0

        if target_key[0] == "p":
            p_idx = target_key[1]
            if 0 <= p_idx < len(doc.paragraphs):
                p_elem = doc.paragraphs[p_idx]._element
        elif target_key[0] == "tbl":
            _, t_idx, r_idx, c_idx = target_key
            if (
                0 <= t_idx < len(doc.tables)
                and 0 <= r_idx < len(doc.tables[t_idx].rows)
                and 0 <= c_idx < len(doc.tables[t_idx].rows[r_idx].cells)
            ):
                cell = doc.tables[t_idx].rows[r_idx].cells[c_idx]
                # Map single-paragraph spans inside the cell
                if len(cell.paragraphs) == 1:
                    p_elem = cell.paragraphs[0]._element
                else:
                    # Check if all items fall inside cell.paragraphs[0]
                    first_len = len(cell.paragraphs[0].text)
                    if all((it.char_end or 0) <= first_len for _, it in group):
                        p_elem = cell.paragraphs[0]._element
                        para_offset_shift = 0

        if p_elem is None:
            for idx, item in group:
                outcomes_by_idx[idx] = AnnotationOutcome(
                    anchor_id=item.anchor_id,
                    finding_id=item.finding_id,
                    analysis_module=item.analysis_module,
                    annotation_type="report_only",
                    annotation_status=AnnotationStatus.SKIPPED_UNSUPPORTED.value,
                    exact_excerpt=item.exact_excerpt,
                    comment_text=None,
                    highlight_color=None,
                    severity=item.severity,
                    match_method=item.matching_method,
                    confidence=item.matching_confidence,
                    reason="Target paragraph or multi-paragraph table cell could not be resolved safely.",
                )
            continue

        # Sort by (char_start, char_end) and filter overlapping ranges
        sorted_group = sorted(group, key=lambda pair: (pair[1].char_start or 0, pair[1].char_end or 0))
        accepted_spans: list[tuple[int, int, int, str, int, AnnotationInput, str]] = []
        last_end = -1

        for idx, item in sorted_group:
            s_start = (item.char_start or 0) - para_offset_shift
            s_end = (item.char_end or 0) - para_offset_shift
            if s_start < last_end:
                outcomes_by_idx[idx] = AnnotationOutcome(
                    anchor_id=item.anchor_id,
                    finding_id=item.finding_id,
                    analysis_module=item.analysis_module,
                    annotation_type="report_only",
                    annotation_status=AnnotationStatus.SKIPPED_OVERLAP.value,
                    exact_excerpt=item.exact_excerpt,
                    comment_text=None,
                    highlight_color=None,
                    severity=item.severity,
                    match_method=item.matching_method,
                    confidence=item.matching_confidence,
                    reason="Overlaps an already-applied annotation range in the same paragraph/cell.",
                )
                continue

            cid = next_cid
            next_cid += 1
            color = SEVERITY_HIGHLIGHT_MAP.get(item.severity.lower(), "yellow")
            comment_text = build_reviewer_comment_text(item)
            accepted_spans.append((s_start, s_end, cid, color, idx, item, comment_text))
            last_end = s_end

        if accepted_spans:
            ok = _apply_spans_to_paragraph(
                p_elem,
                [(s, e, cid, col) for s, e, cid, col, _, _, _ in accepted_spans],
            )
            if ok:
                for s, e, cid, col, idx, item, comment_text in accepted_spans:
                    _append_comment_element(
                        comments_root,
                        comment_id=cid,
                        comment_text=comment_text,
                        created_iso=created_iso,
                    )
                    outcomes_by_idx[idx] = AnnotationOutcome(
                        anchor_id=item.anchor_id,
                        finding_id=item.finding_id,
                        analysis_module=item.analysis_module,
                        annotation_type="highlight_and_comment",
                        annotation_status=AnnotationStatus.APPLIED.value,
                        exact_excerpt=item.exact_excerpt,
                        comment_text=comment_text,
                        highlight_color=col,
                        severity=item.severity,
                        match_method=item.matching_method,
                        confidence=item.matching_confidence,
                        reason=None,
                    )
                    applied_count += 1
            else:
                for _, _, _, _, idx, item, _ in accepted_spans:
                    outcomes_by_idx[idx] = AnnotationOutcome(
                        anchor_id=item.anchor_id,
                        finding_id=item.finding_id,
                        analysis_module=item.analysis_module,
                        annotation_type="report_only",
                        annotation_status=AnnotationStatus.SKIPPED_UNSUPPORTED.value,
                        exact_excerpt=item.exact_excerpt,
                        comment_text=None,
                        highlight_color=None,
                        severity=item.severity,
                        match_method=item.matching_method,
                        confidence=item.matching_confidence,
                        reason="Run offsets did not align with XML runs (e.g. non-text XML element).",
                    )

    comments_part._blob = etree.tostring(
        comments_root,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )

    out_buf = io.BytesIO()
    doc.save(out_buf)
    docx_bytes = out_buf.getvalue()
    _validate_generated_docx(docx_bytes)

    outcomes = [outcomes_by_idx[i] for i in range(len(items))]
    skipped_count = len(outcomes) - applied_count
    return DocxAnnotationResult(
        docx_bytes=docx_bytes,
        file_size=len(docx_bytes),
        file_hash=hashlib.sha256(docx_bytes).hexdigest(),
        applied_count=applied_count,
        skipped_count=skipped_count,
        outcomes=outcomes,
    )
