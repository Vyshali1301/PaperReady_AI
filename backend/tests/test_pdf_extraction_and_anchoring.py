import io

from fastapi import status
from PIL import Image
import pymupdf
import pytest

from app.core.exceptions import AppError
from app.modules.annotations import match_finding_to_document
from app.modules.document import extract_pdf_content, validate_manuscript_upload


def _build_pdf_bytes(
    pages_text: list[str],
    *,
    title: str = "PDF Test Paper",
    author: str = "PDF Author",
    image_only_pages: set[int] | None = None,
) -> bytes:
    doc = pymupdf.open()
    doc.set_metadata({"title": title, "author": author})
    image_only_pages = image_only_pages or set()

    img = Image.new("RGB", (120, 80), color=(200, 210, 220))
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    img_bytes = img_buf.getvalue()

    for idx, text in enumerate(pages_text, start=1):
        page = doc.new_page()
        if idx in image_only_pages:
            page.insert_image(pymupdf.Rect(50, 50, 250, 200), stream=img_bytes)
        elif text:
            page.insert_text((72, 72), text, fontsize=11)

    out = doc.tobytes()
    doc.close()
    return out


def test_single_and_seven_page_pdf_extraction_metadata_and_unicode() -> None:
    single = _build_pdf_bytes(["Abstract\nCafé résumé — single page PDF content."])
    res_single = extract_pdf_content(
        raw_bytes=single,
        original_filename="single.pdf",
        file_size=len(single),
    )
    assert res_single.metadata["page_count"] == 1
    assert res_single.metadata["title"] == "PDF Test Paper"
    assert res_single.metadata["author"] == "PDF Author"
    assert res_single.metadata["ocr_available"] is False
    assert "Café résumé" in res_single.content["pages"][0]["text"]
    blk = res_single.content["pages"][0]["blocks"][0]
    assert len(blk["bbox"]) == 4
    assert blk["raw_text"][blk["char_start"] : blk["char_end"]] == blk["raw_text"]

    seven = _build_pdf_bytes(
        [
            "Abstract\nThis seven page manuscript studies PDF extraction.",
            "1. Introduction\nPage two introduces the problem [1].",
            "2. Related Work\nPage three reviews prior systems.",
            "3. Methodology\nPage four explains Figure 2 architecture.",
            "4. Results\nPage five reports evaluation metrics.",
            "",  # Empty page
            "References\n[1] Doe, J. (2025). Study. Conf.",
        ]
    )
    res_seven = extract_pdf_content(
        raw_bytes=seven,
        original_filename="seven.pdf",
        file_size=len(seven),
    )
    assert res_seven.metadata["page_count"] == 7
    assert [p["page_number"] for p in res_seven.content["pages"]] == [1, 2, 3, 4, 5, 6, 7]
    assert res_seven.content["pages"][5]["text"] == ""
    assert res_seven.content["pages"][5]["is_scanned"] is False


def test_scanned_and_mixed_pdf_detection_and_ocr_limitation() -> None:
    fully_scanned = _build_pdf_bytes(["", ""], image_only_pages={1, 2})
    res_full = extract_pdf_content(
        raw_bytes=fully_scanned,
        original_filename="scanned.pdf",
        file_size=len(fully_scanned),
    )
    assert res_full.content["scanned_detection"]["has_scanned_pages"] is True
    assert res_full.content["scanned_detection"]["is_fully_scanned"] is True
    assert res_full.content["scanned_detection"]["scanned_pages"] == [1, 2]
    assert res_full.content["scanned_detection"]["ocr_available"] is False
    assert res_full.has_warnings is True

    mixed = _build_pdf_bytes(
        ["Abstract\nSelectable text on page 1.", ""],
        image_only_pages={2},
    )
    res_mixed = extract_pdf_content(
        raw_bytes=mixed,
        original_filename="mixed.pdf",
        file_size=len(mixed),
    )
    assert res_mixed.content["scanned_detection"]["scanned_pages"] == [2]
    assert res_mixed.content["scanned_detection"]["is_fully_scanned"] is False
    assert res_mixed.content["pages"][0]["is_scanned"] is False
    assert res_mixed.content["pages"][1]["is_scanned"] is True

    # Cannot anchor text onto scanned page
    anchor = match_finding_to_document(
        res_mixed.content,
        finding_id="scan-1",
        analysis_module="structure",
        issue_category="UNKNOWN",
        severity="info",
        excerpt="Text only in image",
        source_format="pdf",
    )
    assert anchor.matching_method == "UNANCHORED"
    assert anchor.page_number is None


def test_pdf_anchoring_exact_fuzzy_ambiguous_and_missing() -> None:
    pdf_bytes = _build_pdf_bytes(
        [
            "Abstract\nWe evaluate deterministic PDF anchoring.",
            "1. Introduction\nRepeated statement appears here.\nSee Figure 3 for details.",
            "2. Discussion\nRepeated statement appears here.\nUnique fuzzy sentence with extra spaces.",
        ]
    )
    content = extract_pdf_content(
        raw_bytes=pdf_bytes,
        original_filename="anch.pdf",
        file_size=len(pdf_bytes),
    ).content

    exact = match_finding_to_document(
        content,
        finding_id="pdf-ex-1",
        analysis_module="cross_references",
        issue_category="ISSUE",
        severity="high",
        excerpt="See Figure 3 for details.",
        source_format="pdf",
    )
    assert exact.matching_method == "EXACT"
    assert exact.page_number == 2
    assert exact.block_index is not None
    assert exact.bbox is not None and len(exact.bbox) == 4

    # Repeated text across pages 2 & 3 without page/context hint -> must not guess
    amb = match_finding_to_document(
        content,
        finding_id="pdf-amb-1",
        analysis_module="ai_writing",
        issue_category="WARNING",
        severity="low",
        excerpt="Repeated statement appears here.",
        source_format="pdf",
    )
    assert amb.matching_method == "UNANCHORED"

    # Narrowed with page_number_hint=3 -> EXACT on page 3
    disamb = match_finding_to_document(
        content,
        finding_id="pdf-amb-2",
        analysis_module="ai_writing",
        issue_category="WARNING",
        severity="low",
        excerpt="Repeated statement appears here.",
        source_format="pdf",
        page_number_hint=3,
    )
    assert disamb.matching_method == "EXACT"
    assert disamb.page_number == 3

    # Fuzzy match
    fuz = match_finding_to_document(
        content,
        finding_id="pdf-fuz-1",
        analysis_module="citations",
        issue_category="WARNING",
        severity="medium",
        excerpt="Unique fuzzy  sentence  with extra spaces.",
        source_format="pdf",
    )
    assert fuz.matching_method == "FUZZY"
    assert fuz.page_number == 3


def test_pdf_upload_validation_rejects_invalid_and_encrypted() -> None:
    with pytest.raises(AppError) as exc_ext:
        validate_manuscript_upload(filename="notes.txt", content_type="text/plain", raw_bytes=b"abc")
    assert exc_ext.value.status_code == status.HTTP_400_BAD_REQUEST

    with pytest.raises(AppError) as exc_bad:
        validate_manuscript_upload(filename="bad.pdf", content_type="application/pdf", raw_bytes=b"not a pdf")
    assert exc_bad.value.code == "invalid_pdf_file"

    # Encrypted PDF rejection
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret")
    enc_bytes = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    doc.close()

    with pytest.raises(AppError) as exc_enc:
        validate_manuscript_upload(filename="enc.pdf", content_type="application/pdf", raw_bytes=enc_bytes)
    assert exc_enc.value.code == "encrypted_pdf"
