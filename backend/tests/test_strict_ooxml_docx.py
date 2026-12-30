import hashlib
import io
import zipfile

from docx import Document
from docx.oxml.ns import qn
import pytest

from app.core.config import settings
from app.modules.annotations import AnnotationInput, generate_annotated_docx
from app.modules.document.extractor import extract_docx_content
from app.modules.document.ooxml_compat import (
    OoxmlFormat,
    OoxmlPackageError,
    map_ooxml_uri,
    prepare_docx_for_processing,
)


def _build_strict_docx_bytes(
    *,
    include_media: bool = True,
    body_mentions_purl: bool = False,
) -> bytes:
    """
    Build a genuine Strict OOXML (ISO/IEC 29500 Strict) DOCX ZIP package
    from a python-docx Transitional baseline, converting package relationships
    and XML namespaces to Strict purl.oclc.org URIs plus Strict-only attributes.
    """
    d = Document()
    d.core_properties.title = "Strict Research Manuscript"
    d.core_properties.author = "Strict Author"
    d.add_heading("Abstract", level=1)
    d.add_paragraph("Concise abstract for Strict OOXML extraction.")
    d.add_heading("1. Introduction", level=1)
    intro_text = "See Figure 7 for missing target."
    if body_mentions_purl:
        intro_text += " Reference URI http://purl.oclc.org/ooxml/wordprocessingml/main in prose."
    d.add_paragraph(intro_text)
    tbl = d.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Metric"
    tbl.cell(0, 1).text = "Value"
    tbl.cell(1, 0).text = "Accuracy"
    tbl.cell(1, 1).text = "0.95"

    buf = io.BytesIO()
    d.save(buf)
    buf.seek(0)

    # Convert Transitional URIs to Strict OOXML URIs inside XML/rels entries
    replacements = [
        (
            b"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
            b"http://purl.oclc.org/ooxml/wordprocessingml/main",
        ),
        (
            b"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
            b"http://purl.oclc.org/ooxml/officeDocument/relationships",
        ),
        (
            b"http://schemas.openxmlformats.org/drawingml/2006/main",
            b"http://purl.oclc.org/ooxml/drawingml/main",
        ),
        (
            b"http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
            b"http://purl.oclc.org/ooxml/drawingml/wordprocessingDrawing",
        ),
        (
            b"http://schemas.openxmlformats.org/officeDocument/2006/math",
            b"http://purl.oclc.org/ooxml/officeDocument/math",
        ),
        (
            b"http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
            b"http://purl.oclc.org/ooxml/officeDocument/extendedProperties",
        ),
    ]

    out = io.BytesIO()
    with zipfile.ZipFile(buf, "r") as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename.endswith((".xml", ".rels")):
                for old, new in replacements:
                    data = data.replace(old, new)
                if info.filename == "word/document.xml":
                    data = data.replace(b"<w:document ", b'<w:document conformance="strict" ', 1)
            zout.writestr(info.filename, data)
        if include_media:
            zout.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\nFAKEPNG")
    return out.getvalue()


def test_uri_mapping_handles_strict_to_transitional_specs() -> None:
    assert (
        map_ooxml_uri("http://purl.oclc.org/ooxml/officeDocument/extendedProperties")
        == "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
    )
    assert (
        map_ooxml_uri("http://purl.oclc.org/ooxml/wordprocessingml/main")
        == "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    )
    assert (
        map_ooxml_uri("http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument")
        == "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    )
    assert map_ooxml_uri("https://example.org/unrelated") == "https://example.org/unrelated"


def test_transitional_fast_path_and_false_positive_prose_protection() -> None:
    d = Document()
    d.add_paragraph("Prose mentioning http://purl.oclc.org/ooxml/wordprocessingml/main literally.")
    buf = io.BytesIO()
    d.save(buf)
    raw = buf.getvalue()

    pkg = prepare_docx_for_processing(raw)
    assert pkg.ooxml_format == OoxmlFormat.TRANSITIONAL
    assert pkg.normalized is False
    assert pkg.raw_bytes == raw


def test_strict_ooxml_detection_normalization_extraction_and_media_preservation() -> None:
    strict_bytes = _build_strict_docx_bytes(include_media=True, body_mentions_purl=True)
    orig_hash = hashlib.sha256(strict_bytes).hexdigest()

    pkg = prepare_docx_for_processing(strict_bytes)
    assert pkg.ooxml_format == OoxmlFormat.STRICT
    assert pkg.normalized is True
    assert "http://purl.oclc.org/ooxml/wordprocessingml/main" in pkg.mapped_uris

    # Verify ZIP integrity, no duplicates, and binary media preserved
    with zipfile.ZipFile(io.BytesIO(pkg.raw_bytes), "r") as zf:
        names = zf.namelist()
        assert len(names) == len(set(names))
        assert zf.read("word/media/image1.png") == b"\x89PNG\r\n\x1a\nFAKEPNG"

    # Extract full content and verify prose literal purl URL was NOT corrupted
    extracted = extract_docx_content(
        raw_bytes=strict_bytes,
        original_filename="strict_paper.docx",
        file_size=len(strict_bytes),
    )
    assert extracted.metadata["ooxml_format"] == "strict"
    assert extracted.metadata["title"] == "Strict Research Manuscript"
    assert extracted.metadata["author"] == "Strict Author"
    assert len(extracted.content["headings"]) == 2
    assert len(extracted.content["tables"]) == 1
    para_texts = [p["text"] for p in extracted.content["paragraphs"]]
    assert any("See Figure 7 for missing target." in t for t in para_texts)
    assert any("http://purl.oclc.org/ooxml/wordprocessingml/main" in t for t in para_texts)

    # Original bytes untouched
    assert hashlib.sha256(strict_bytes).hexdigest() == orig_hash


def test_strict_ooxml_docx_annotation_highlights_and_comments() -> None:
    strict_bytes = _build_strict_docx_bytes(include_media=False)
    orig_hash = hashlib.sha256(strict_bytes).hexdigest()
    extracted = extract_docx_content(
        raw_bytes=strict_bytes,
        original_filename="strict_paper.docx",
        file_size=len(strict_bytes),
    )
    target_para = next(
        p for p in extracted.content["paragraphs"] if "Figure 7" in p["text"]
    )
    start = target_para["raw_text"].index("Figure 7")
    end = start + len("Figure 7")

    res = generate_annotated_docx(
        strict_bytes,
        [
            AnnotationInput(
                anchor_id=None,
                finding_id="xref-missing-targets",
                analysis_module="cross_references",
                title="Missing Figure 7",
                explanation="Figure 7 has no caption.",
                evidence="Figure 7",
                suggested_action="Add Figure 7 caption.",
                severity="high",
                finding_status="ISSUE",
                matching_method="EXACT",
                matching_confidence=1.0,
                paragraph_index=target_para["index"],
                table_index=None,
                table_row_index=None,
                table_col_index=None,
                char_start=start,
                char_end=end,
                exact_excerpt="Figure 7",
            )
        ],
    )
    assert res.applied_count == 1
    assert hashlib.sha256(strict_bytes).hexdigest() == orig_hash

    reopened = Document(io.BytesIO(res.docx_bytes))
    hl_count = sum(len(p._element.findall(f".//{qn('w:highlight')}")) for p in reopened.paragraphs)
    assert hl_count >= 1
    with zipfile.ZipFile(io.BytesIO(res.docx_bytes), "r") as zf:
        assert "word/comments.xml" in zf.namelist()
        assert "xref-missing-targets" in zf.read("word/comments.xml").decode("utf-8")


def test_ooxml_compat_security_and_malformed_package_rejections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Not a ZIP
    with pytest.raises(OoxmlPackageError):
        prepare_docx_for_processing(b"not-a-zip")

    # 2. Missing required package part
    missing_buf = io.BytesIO()
    with zipfile.ZipFile(missing_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
    with pytest.raises(OoxmlPackageError):
        prepare_docx_for_processing(missing_buf.getvalue())

    # 3. Path traversal
    trav_buf = io.BytesIO()
    with zipfile.ZipFile(trav_buf, "w") as zf:
        zf.writestr("../evil.xml", "<x/>")
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("_rels/.rels", "<Relationships/>")
        zf.writestr("word/document.xml", "<w:document/>")
    with pytest.raises(OoxmlPackageError):
        prepare_docx_for_processing(trav_buf.getvalue())

    # 4. Excessive entry count
    monkeypatch.setattr(settings, "MAX_DOCX_ARCHIVE_FILES", 2)
    many_buf = io.BytesIO()
    with zipfile.ZipFile(many_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("_rels/.rels", "<Relationships/>")
        zf.writestr("word/document.xml", "<w:document/>")
    with pytest.raises(OoxmlPackageError):
        prepare_docx_for_processing(many_buf.getvalue())
