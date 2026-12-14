import io

from docx import Document

from app.modules.annotations import match_finding_to_document
from app.modules.document import extract_docx_content


def _build_rich_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("Abstract", level=1)
    doc.add_paragraph("We present a deterministic verification system.")
    doc.add_paragraph("")  # Empty paragraph

    doc.add_heading("1. Introduction", level=1)
    # Multi-run paragraph
    p_multi = doc.add_paragraph()
    p_multi.add_run("Figure 4 ")
    r_bold = p_multi.add_run("shows the proposed ")
    r_bold.bold = True
    p_multi.add_run("architecture in detail.")

    # Repeated sentences / identical excerpts
    doc.add_paragraph("Repeated claim appears here with alpha context.")
    doc.add_paragraph("Repeated claim appears here with beta context.")

    # Unicode & smart-quote paragraph
    doc.add_paragraph("Café résumé — “quoted” finding with café unicode.")

    doc.add_heading("2. Results", level=1)
    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Metric"
    tbl.cell(0, 1).text = "Score"
    tbl.cell(1, 0).text = "Precision"
    tbl.cell(1, 1).text = "TableCellTargetValue"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_docx_extraction_preserves_runs_offsets_tables_and_empty_paragraphs() -> None:
    raw = _build_rich_docx_bytes()
    res = extract_docx_content(raw_bytes=raw, original_filename="rich.docx", file_size=len(raw))
    paras = res.content["paragraphs"]
    assert paras[2]["text"] == ""
    assert paras[2]["raw_text"] == ""
    assert paras[4]["section"] == "1. Introduction"
    assert len(paras[4]["runs"]) == 3
    assert paras[4]["runs"][1]["char_start"] == len("Figure 4 ")
    assert res.content["tables"][0]["section"] == "2. Results"
    assert len(res.content["tables"][0]["cells"]) == 4


def test_exact_multi_run_and_offset_correctness() -> None:
    raw = _build_rich_docx_bytes()
    content = extract_docx_content(raw_bytes=raw, original_filename="rich.docx", file_size=len(raw)).content

    anchor = match_finding_to_document(
        content,
        finding_id="xref-1",
        analysis_module="cross_references",
        issue_category="ISSUE",
        severity="high",
        excerpt="Figure 4 shows the proposed architecture",
    )
    assert anchor.matching_method == "EXACT"
    assert anchor.matching_confidence == 1.0
    assert anchor.paragraph_index == 4
    assert anchor.section_name == "1. Introduction"
    p_raw = content["paragraphs"][4]["raw_text"]
    assert p_raw[anchor.char_start : anchor.char_end] == "Figure 4 shows the proposed architecture"


def test_repeated_excerpts_ambiguity_and_context_disambiguation() -> None:
    raw = _build_rich_docx_bytes()
    content = extract_docx_content(raw_bytes=raw, original_filename="rich.docx", file_size=len(raw)).content

    # Ambiguous without context -> must NOT pick an arbitrary match
    amb = match_finding_to_document(
        content,
        finding_id="rep-1",
        analysis_module="ai_writing",
        issue_category="WARNING",
        severity="low",
        excerpt="Repeated claim appears here",
        section_hint="1. Introduction",
    )
    assert amb.matching_method == "SECTION_ONLY"
    assert amb.char_start is None

    # Disambiguated with context_after -> EXACT
    ctx = match_finding_to_document(
        content,
        finding_id="rep-2",
        analysis_module="ai_writing",
        issue_category="WARNING",
        severity="low",
        excerpt="Repeated claim appears here",
        context_after="with beta context.",
    )
    assert ctx.matching_method == "EXACT"
    assert ctx.paragraph_index == 6
    assert "beta context" in (ctx.context_after or "")


def test_fuzzy_unicode_table_heading_section_only_and_unanchored() -> None:
    raw = _build_rich_docx_bytes()
    content = extract_docx_content(raw_bytes=raw, original_filename="rich.docx", file_size=len(raw)).content

    # Fuzzy match (straight quotes / double space vs smart quotes in DOCX) -> FUZZY, never EXACT
    fuzzy = match_finding_to_document(
        content,
        finding_id="fuz-1",
        analysis_module="citations",
        issue_category="WARNING",
        severity="medium",
        excerpt='Café résumé - "quoted"  finding with café unicode.',
    )
    assert fuzzy.matching_method == "FUZZY"
    assert 0.65 <= fuzzy.matching_confidence < 0.95
    assert fuzzy.char_start is not None

    # Table-cell match
    tbl = match_finding_to_document(
        content,
        finding_id="tbl-1",
        analysis_module="figures_tables",
        issue_category="ISSUE",
        severity="medium",
        excerpt="TableCellTargetValue",
    )
    assert tbl.matching_method == "EXACT"
    assert tbl.table_index == 0
    assert tbl.table_row_index == 1
    assert tbl.table_col_index == 1

    # Heading location match
    hdg = match_finding_to_document(
        content,
        finding_id="hdg-1",
        analysis_module="structure",
        issue_category="PASS",
        severity="info",
        excerpt="1. Introduction",
    )
    assert hdg.matching_method == "EXACT"
    assert hdg.paragraph_index == 3

    # Section-only fallback
    sec_only = match_finding_to_document(
        content,
        finding_id="sec-1",
        analysis_module="structure",
        issue_category="WARNING",
        severity="low",
        excerpt="Nonexistent sentence in abstract",
        section_hint="Abstract",
    )
    assert sec_only.matching_method == "SECTION_ONLY"
    assert sec_only.paragraph_index == 0

    # Unanchored fallback
    unanch = match_finding_to_document(
        content,
        finding_id="un-1",
        analysis_module="formatting",
        issue_category="UNKNOWN",
        severity="info",
        excerpt="Completely missing text",
        section_hint="Appendix",
    )
    assert unanch.matching_method == "UNANCHORED"
    assert unanch.matching_confidence == 0.0
    assert unanch.char_start is None
