import pytest

from app.modules.document.extractor import extract_docx_content
from tests.conftest import build_docx_bytes


def test_extract_docx_content_extracts_metadata_headings_paragraphs_and_tables() -> None:
    payload = build_docx_bytes(
        title="Conference Readiness Study",
        author="Jane Doe",
        subject="NLP",
        headings=[("1. Introduction", 1), ("1.1 Background", 2)],
        paragraphs=["First body paragraph.", "Second body paragraph."],
        table_rows=[["Metric", "Score"], ["Precision", "0.91"]],
    )

    result = extract_docx_content(
        raw_bytes=payload,
        original_filename="study.docx",
        file_size=len(payload),
    )

    assert result.metadata["title"] == "Conference Readiness Study"
    assert result.metadata["author"] == "Jane Doe"
    assert result.metadata["subject"] == "NLP"
    assert result.content["structure"]["heading_count"] == 2
    assert result.content["structure"]["paragraph_count"] == 4
    assert result.content["structure"]["table_count"] == 1
    assert result.content["headings"][0]["text"] == "1. Introduction"
    assert result.content["headings"][0]["level"] == 1
    assert result.content["tables"][0]["rows"] == [["Metric", "Score"], ["Precision", "0.91"]]
    assert len(result.content["ordered_blocks"]) == 5
    assert result.content["limitations"]


def test_extract_docx_content_handles_empty_document_with_warnings() -> None:
    payload = build_docx_bytes(
        title="",
        author="",
        subject="",
        headings=[],
        paragraphs=[],
        table_rows=None,
    )
    # Build truly empty doc
    import io
    from docx import Document

    buf = io.BytesIO()
    Document().save(buf)
    empty_bytes = buf.getvalue()

    result = extract_docx_content(
        raw_bytes=empty_bytes,
        original_filename="empty.docx",
        file_size=len(empty_bytes),
    )
    assert result.has_warnings is True
    assert any("no extractable" in w.lower() for w in result.content["warnings"])


def test_extract_docx_content_raises_on_malformed_bytes() -> None:
    with pytest.raises(ValueError):
        extract_docx_content(
            raw_bytes=b"corrupt-bytes",
            original_filename="broken.docx",
            file_size=13,
        )
