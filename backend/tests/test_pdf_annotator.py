import hashlib
import io

from PIL import Image
import pymupdf
import pytest

from app.models.annotation import AnnotationStatus
from app.modules.annotations import (
    AnnotationInput,
    PdfAnnotationInputError,
    generate_annotated_pdf,
    match_finding_to_document,
)
from app.modules.document.pdf_extractor import extract_pdf_content


def _make_item(
    *,
    finding_id: str,
    title: str = "Issue Title",
    explanation: str = "Detailed issue explanation.",
    evidence: str | None = "Observed text.",
    suggested_action: str | None = "Fix the issue.",
    severity: str = "high",
    finding_status: str = "ISSUE",
    matching_method: str = "EXACT",
    matching_confidence: float = 1.0,
    page_number: int | None = 1,
    block_index: int | None = 0,
    bbox: list[float] | None = None,
    char_start: int | None = 0,
    char_end: int | None = 10,
    exact_excerpt: str | None = None,
) -> AnnotationInput:
    return AnnotationInput(
        anchor_id=None,
        finding_id=finding_id,
        analysis_module="figures_tables",
        title=title,
        explanation=explanation,
        evidence=evidence,
        suggested_action=suggested_action,
        severity=severity,
        finding_status=finding_status,
        matching_method=matching_method,
        matching_confidence=matching_confidence,
        paragraph_index=None,
        table_index=None,
        table_row_index=None,
        table_col_index=None,
        char_start=char_start,
        char_end=char_end,
        exact_excerpt=exact_excerpt,
        page_number=page_number,
        block_index=block_index,
        bbox=bbox,
    )


def _build_pdf_bytes(pages_spec: list[dict]) -> bytes:
    doc = pymupdf.open()
    for spec in pages_spec:
        w = spec.get("width", 595)
        h = spec.get("height", 842)
        page = doc.new_page(width=w, height=h)
        for txt_item in spec.get("texts", []):
            pos, text = txt_item
            page.insert_text(pos, text, fontsize=11)
        for textbox_item in spec.get("textboxes", []):
            rect, text = textbox_item
            page.insert_textbox(pymupdf.Rect(rect), text, fontsize=11)
        if spec.get("existing_annot"):
            r = pymupdf.Rect(spec["existing_annot"])
            a = page.add_highlight_annot(r)
            a.set_info(title="Existing Reviewer", content="Pre-existing note")
            a.update()
        if spec.get("image"):
            img = Image.new("RGB", (200, 200), color=(220, 220, 220))
            ibuf = io.BytesIO()
            img.save(ibuf, format="PNG")
            page.insert_image(pymupdf.Rect(50, 50, 300, 300), stream=ibuf.getvalue())
        if spec.get("rotation"):
            page.set_rotation(spec["rotation"])
    raw = doc.tobytes()
    doc.close()
    return raw


def test_single_page_pdf_exact_highlight_and_comment_metadata() -> None:
    pdf_bytes = _build_pdf_bytes([
        {
            "texts": [
                ((72, 100), "See Figure 9 for the missing experimental ablation."),
                ((72, 140), "Secondary citation [42] requires verification."),
            ],
            "existing_annot": [70, 88, 120, 105],
        }
    ])
    orig_hash = hashlib.sha256(pdf_bytes).hexdigest()
    extracted = extract_pdf_content(raw_bytes=pdf_bytes, original_filename="single.pdf", file_size=len(pdf_bytes))

    a1 = match_finding_to_document(
        extracted.content,
        finding_id="fig_missing_9",
        analysis_module="figures_tables",
        issue_category="ISSUE",
        severity="high",
        excerpt="Figure 9",
        source_format="pdf",
    )
    a2 = match_finding_to_document(
        extracted.content,
        finding_id="cit_42",
        analysis_module="citations",
        issue_category="WARNING",
        severity="medium",
        excerpt="citation [42]",
        source_format="pdf",
    )
    assert a1.matching_method == "EXACT"
    assert a2.matching_method == "EXACT"

    res = generate_annotated_pdf(
        pdf_bytes,
        [
            _make_item(
                finding_id=a1.finding_id,
                title="Missing Figure 9",
                explanation="Figure 9 is referenced but no caption exists.",
                suggested_action="Add Figure 9 caption or correct reference.",
                severity="high",
                page_number=a1.page_number,
                block_index=a1.block_index,
                bbox=a1.bbox,
                char_start=a1.char_start,
                char_end=a1.char_end,
                exact_excerpt=a1.exact_excerpt,
            ),
            _make_item(
                finding_id=a2.finding_id,
                title="Unverified citation [42]",
                explanation="Citation [42] has no matching reference entry.",
                suggested_action="Add reference [42].",
                severity="medium",
                finding_status="WARNING",
                page_number=a2.page_number,
                block_index=a2.block_index,
                bbox=a2.bbox,
                char_start=a2.char_start,
                char_end=a2.char_end,
                exact_excerpt=a2.exact_excerpt,
            ),
        ],
        extracted_content=extracted.content,
    )

    assert hashlib.sha256(pdf_bytes).hexdigest() == orig_hash
    assert res.applied_count == 2
    assert res.skipped_count == 0

    reopened = pymupdf.open(stream=res.pdf_bytes, filetype="pdf")
    try:
        page = reopened.load_page(0)
        annots = list(page.annots() or [])
        # 1 pre-existing + 2 new highlight annotations
        assert len(annots) == 3
        new_contents = [(a.info or {}).get("content", "") for a in annots if (a.info or {}).get("title") == "PaperReady AI"]
        assert len(new_contents) == 2
        assert any("fig_missing_9" in c and "Suggested Correction: Add Figure 9" in c for c in new_contents)
        assert any("cit_42" in c and "Unverified citation [42]" in c for c in new_contents)
        # Pre-existing annotation preserved
        assert any((a.info or {}).get("title") == "Existing Reviewer" for a in annots)
    finally:
        reopened.close()


def test_seven_page_multiline_unicode_rotated_and_mixed_sizes() -> None:
    pages = [
        {"width": 595, "height": 842, "texts": [((72, 100), "Page 1 Introduction text.")]},
        {"width": 612, "height": 792, "texts": [((72, 100), "Page 2 Letter size café naïve résumé.")]},
        {
            "width": 595,
            "height": 842,
            "textboxes": [
                (
                    [72, 100, 260, 200],
                    "This multi-line passage discusses Figure 12 across wrapped lines for verification.",
                )
            ],
        },
        {"width": 595, "height": 842, "texts": [((72, 100), "Page 4 rotated content check.")], "rotation": 90},
        {"width": 595, "height": 842, "texts": [((72, 100), "Page 5 Results summary.")]},
        {"width": 595, "height": 842, "texts": [((72, 100), "Page 6 Discussion.")]},
        {"width": 595, "height": 842, "texts": [((72, 100), "Page 7 Conclusion.")]},
    ]
    pdf_bytes = _build_pdf_bytes(pages)
    extracted = extract_pdf_content(raw_bytes=pdf_bytes, original_filename="seven.pdf", file_size=len(pdf_bytes))

    a_unicode = match_finding_to_document(
        extracted.content,
        finding_id="f_unicode",
        analysis_module="ai_writing",
        issue_category="WARNING",
        severity="low",
        excerpt="café naïve résumé",
        source_format="pdf",
    )
    a_multi = match_finding_to_document(
        extracted.content,
        finding_id="f_multiline",
        analysis_module="figures_tables",
        issue_category="ISSUE",
        severity="high",
        excerpt="discusses Figure 12 across wrapped lines",
        source_format="pdf",
    )
    a_rot = match_finding_to_document(
        extracted.content,
        finding_id="f_rotated",
        analysis_module="structure",
        issue_category="INFO",
        severity="info",
        excerpt="rotated content check",
        source_format="pdf",
    )

    assert a_unicode.page_number == 2
    assert a_multi.page_number == 3
    assert a_rot.page_number == 4

    res = generate_annotated_pdf(
        pdf_bytes,
        [
            _make_item(
                finding_id=a.finding_id,
                severity=a.severity,
                page_number=a.page_number,
                block_index=a.block_index,
                bbox=a.bbox,
                char_start=a.char_start,
                char_end=a.char_end,
                exact_excerpt=a.exact_excerpt,
            )
            for a in (a_unicode, a_multi, a_rot)
        ],
        extracted_content=extracted.content,
    )
    assert res.applied_count == 3
    assert res.skipped_count == 0

    reopened = pymupdf.open(stream=res.pdf_bytes, filetype="pdf")
    try:
        assert reopened.page_count == 7
        assert len(list(reopened.load_page(1).annots() or [])) == 1
        assert len(list(reopened.load_page(2).annots() or [])) == 1
        assert len(list(reopened.load_page(3).annots() or [])) == 1
    finally:
        reopened.close()


def test_fuzzy_ambiguous_missing_coords_invalid_page_and_scanned_page() -> None:
    pdf_bytes = _build_pdf_bytes([
        {
            "texts": [
                ((72, 100), "Repeated term alpha and repeated term alpha here."),
                ((72, 150), "Fuzzy candidate sentence with slight spacing."),
            ]
        },
        {"image": True},  # Page 2 is scanned / image-only
    ])
    extracted = extract_pdf_content(raw_bytes=pdf_bytes, original_filename="mixed.pdf", file_size=len(pdf_bytes))
    p1_blocks = extracted.content["pages"][0]["blocks"]
    repeated_bbox = p1_blocks[0]["bbox"]
    fuzzy_bbox = p1_blocks[1]["bbox"]

    items = [
        _make_item(
            finding_id="fuzzy_ok",
            matching_method="FUZZY",
            matching_confidence=0.85,
            page_number=1,
            bbox=fuzzy_bbox,
            exact_excerpt="Fuzzy candidate sentence",
        ),
        _make_item(
            finding_id="fuzzy_low",
            matching_method="FUZZY",
            matching_confidence=0.60,
            page_number=1,
            bbox=fuzzy_bbox,
            exact_excerpt="Fuzzy candidate sentence",
        ),
        _make_item(
            finding_id="repeated_ambig",
            matching_method="EXACT",
            matching_confidence=1.0,
            page_number=1,
            bbox=repeated_bbox,
            exact_excerpt="Repeated term",
        ),
        _make_item(
            finding_id="missing_bbox",
            matching_method="EXACT",
            matching_confidence=1.0,
            page_number=1,
            bbox=None,
            exact_excerpt="Fuzzy candidate",
        ),
        _make_item(
            finding_id="bad_page",
            matching_method="EXACT",
            matching_confidence=1.0,
            page_number=99,
            bbox=fuzzy_bbox,
            exact_excerpt="Fuzzy candidate",
        ),
        _make_item(
            finding_id="scanned_p2",
            matching_method="EXACT",
            matching_confidence=1.0,
            page_number=2,
            bbox=[50, 50, 300, 300],
            exact_excerpt="Anything",
        ),
        _make_item(
            finding_id="unanchored_f",
            matching_method="SECTION_ONLY",
            matching_confidence=0.35,
            page_number=1,
            bbox=None,
            exact_excerpt=None,
        ),
    ]

    res = generate_annotated_pdf(pdf_bytes, items, extracted_content=extracted.content)
    by_id = {o.finding_id: o for o in res.outcomes}
    assert by_id["fuzzy_ok"].annotation_status == AnnotationStatus.APPLIED.value
    assert by_id["fuzzy_low"].annotation_status == AnnotationStatus.SKIPPED_AMBIGUOUS.value
    assert by_id["repeated_ambig"].annotation_status == AnnotationStatus.SKIPPED_AMBIGUOUS.value
    assert by_id["missing_bbox"].annotation_status == AnnotationStatus.SKIPPED_UNANCHORED.value
    assert by_id["bad_page"].annotation_status == AnnotationStatus.SKIPPED_UNANCHORED.value
    assert by_id["scanned_p2"].annotation_status == AnnotationStatus.SKIPPED_UNSUPPORTED.value
    assert "OCR" in (by_id["scanned_p2"].reason or "")
    assert by_id["unanchored_f"].annotation_status == AnnotationStatus.SKIPPED_UNANCHORED.value


def test_overlapping_and_duplicate_findings_skipped() -> None:
    pdf_bytes = _build_pdf_bytes([{"texts": [((72, 100), "Overlap target sentence in PDF.")]}])
    extracted = extract_pdf_content(raw_bytes=pdf_bytes, original_filename="ov.pdf", file_size=len(pdf_bytes))
    bbox = extracted.content["pages"][0]["blocks"][0]["bbox"]

    res = generate_annotated_pdf(
        pdf_bytes,
        [
            _make_item(finding_id="f1", page_number=1, bbox=bbox, exact_excerpt="Overlap target sentence"),
            _make_item(finding_id="f2", page_number=1, bbox=bbox, exact_excerpt="target sentence"),
            _make_item(finding_id="f1", page_number=1, bbox=bbox, exact_excerpt="Overlap target sentence"),
        ],
        extracted_content=extracted.content,
    )
    assert res.applied_count == 1
    assert res.skipped_count == 2
    assert res.outcomes[1].annotation_status == AnnotationStatus.SKIPPED_OVERLAP.value
    assert res.outcomes[2].annotation_status == AnnotationStatus.SKIPPED_OVERLAP.value


def test_corrupted_and_encrypted_pdf_rejected() -> None:
    with pytest.raises(PdfAnnotationInputError):
        generate_annotated_pdf(b"not-a-pdf", [])

    # Create encrypted PDF
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((72, 72), "Secret")
    enc_bytes = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    doc.close()

    with pytest.raises(PdfAnnotationInputError):
        generate_annotated_pdf(enc_bytes, [])
