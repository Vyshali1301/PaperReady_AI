import hashlib
import io
import zipfile

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

from app.modules.annotations import AnnotationInput, generate_annotated_docx


def _build_fixture_docx() -> bytes:
    doc = Document()
    doc.add_paragraph("Prefix text. Problematic phrase here. Suffix text.")
    p_multi = doc.add_paragraph()
    r1 = p_multi.add_run("Figure 4 ")
    r1.italic = True
    r2 = p_multi.add_run("shows bold ")
    r2.bold = True
    p_multi.add_run("architecture and Café résumé.")

    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Header"
    tbl.cell(1, 1).text = "CellIssueValue"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_docx_annotator_highlights_comments_multirun_table_and_preserves_original() -> None:
    original_bytes = _build_fixture_docx()
    orig_hash = hashlib.sha256(original_bytes).hexdigest()

    items = [
        # Single-run partial highlight
        AnnotationInput(
            anchor_id=None,
            finding_id="f-single",
            analysis_module="structure",
            title="Short phrase issue",
            explanation="Verify phrasing.",
            evidence="Problematic phrase here.",
            suggested_action="Clarify phrase.",
            severity="medium",
            finding_status="WARNING",
            matching_method="EXACT",
            matching_confidence=1.0,
            paragraph_index=0,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            char_start=13,
            char_end=37,
            exact_excerpt="Problematic phrase here.",
        ),
        # Multi-run + bold/italic preservation + second non-overlapping span in same paragraph (Unicode)
        AnnotationInput(
            anchor_id=None,
            finding_id="f-multi",
            analysis_module="cross_references",
            title="Missing Figure 4",
            explanation="Figure 4 target not found.",
            evidence="Figure 4 shows bold",
            suggested_action="Update figure number.",
            severity="high",
            finding_status="ISSUE",
            matching_method="EXACT",
            matching_confidence=1.0,
            paragraph_index=1,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            char_start=0,
            char_end=19,
            exact_excerpt="Figure 4 shows bold",
        ),
        AnnotationInput(
            anchor_id=None,
            finding_id="f-unicode",
            analysis_module="citations",
            title="Unicode check",
            explanation="Verify unicode citation.",
            evidence="Café résumé",
            suggested_action=None,
            severity="low",
            finding_status="WARNING",
            matching_method="EXACT",
            matching_confidence=1.0,
            paragraph_index=1,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            char_start=37,
            char_end=48,
            exact_excerpt="Café résumé",
        ),
        # Overlapping with f-multi -> must be SKIPPED_OVERLAP
        AnnotationInput(
            anchor_id=None,
            finding_id="f-overlap",
            analysis_module="ai_writing",
            title="Overlapping span",
            explanation="Overlaps Figure 4.",
            evidence="shows bold",
            suggested_action=None,
            severity="low",
            finding_status="WARNING",
            matching_method="EXACT",
            matching_confidence=1.0,
            paragraph_index=1,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            char_start=9,
            char_end=19,
            exact_excerpt="shows bold",
        ),
        # Table cell highlight
        AnnotationInput(
            anchor_id=None,
            finding_id="f-table",
            analysis_module="figures_tables",
            title="Table cell issue",
            explanation="Verify table cell value.",
            evidence="CellIssueValue",
            suggested_action="Check value.",
            severity="medium",
            finding_status="WARNING",
            matching_method="EXACT",
            matching_confidence=1.0,
            paragraph_index=None,
            table_index=0,
            table_row_index=1,
            table_col_index=1,
            char_start=0,
            char_end=14,
            exact_excerpt="CellIssueValue",
        ),
        # Unanchored & low-confidence fuzzy -> skipped
        AnnotationInput(
            anchor_id=None,
            finding_id="f-unanchored",
            analysis_module="formatting",
            title="Page limit unknown",
            explanation="Not supported.",
            evidence=None,
            suggested_action=None,
            severity="info",
            finding_status="UNKNOWN",
            matching_method="UNANCHORED",
            matching_confidence=0.0,
            paragraph_index=None,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            char_start=None,
            char_end=None,
            exact_excerpt=None,
        ),
        AnnotationInput(
            anchor_id=None,
            finding_id="f-fuzzy-low",
            analysis_module="citations",
            title="Low fuzzy",
            explanation="Uncertain match.",
            evidence="uncertain",
            suggested_action=None,
            severity="low",
            finding_status="WARNING",
            matching_method="FUZZY",
            matching_confidence=0.60,
            paragraph_index=0,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            char_start=0,
            char_end=5,
            exact_excerpt="Prefix",
        ),
    ]

    result = generate_annotated_docx(original_bytes, items)
    assert hashlib.sha256(original_bytes).hexdigest() == orig_hash
    assert result.applied_count == 4
    assert result.skipped_count == 3

    statuses = {o.finding_id: o.annotation_status for o in result.outcomes}
    assert statuses["f-single"] == "APPLIED"
    assert statuses["f-multi"] == "APPLIED"
    assert statuses["f-unicode"] == "APPLIED"
    assert statuses["f-table"] == "APPLIED"
    assert statuses["f-overlap"] == "SKIPPED_OVERLAP"
    assert statuses["f-unanchored"] == "SKIPPED_UNANCHORED"
    assert statuses["f-fuzzy-low"] == "SKIPPED_AMBIGUOUS"

    # Independently reopen generated DOCX and inspect OOXML parts
    reopened = Document(io.BytesIO(result.docx_bytes))
    assert reopened.paragraphs[0].text == "Prefix text. Problematic phrase here. Suffix text."
    assert reopened.tables[0].rows[1].cells[1].text == "CellIssueValue"

    # Verify bold/italic formatting preserved on highlighted multi-run paragraph
    highlighted_italic = any(
        r.italic and r._element.xpath(".//w:highlight")
        for r in reopened.paragraphs[1].runs
    )
    highlighted_bold = any(
        r.bold and r._element.xpath(".//w:highlight")
        for r in reopened.paragraphs[1].runs
    )
    assert highlighted_italic is True
    assert highlighted_bold is True

    with zipfile.ZipFile(io.BytesIO(result.docx_bytes), "r") as zf:
        names = set(zf.namelist())
        assert "word/comments.xml" in names
        assert "word/_rels/document.xml.rels" in names
        comments_root = etree.fromstring(zf.read("word/comments.xml"))
        comment_els = comments_root.findall(qn("w:comment"))
        assert len(comment_els) == 4
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "commentRangeStart" in doc_xml
        assert "commentRangeEnd" in doc_xml
        assert "commentReference" in doc_xml
