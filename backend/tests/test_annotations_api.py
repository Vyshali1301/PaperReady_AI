import hashlib
import io
import uuid
import zipfile

from docx import Document
from fastapi.testclient import TestClient
import pymupdf
import pytest

from app.database.session import check_database_connection
from app.main import app
from app.services.storage_service import StorageService

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_annotated_docx_api_live_postgres_download_and_security() -> None:
    _ensure_postgres_or_skip()
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    d = Document()
    d.core_properties.title = f"Annotated Paper {slug}"
    d.core_properties.author = "Test Author"
    d.add_heading("Abstract", level=1)
    d.add_paragraph("Short abstract for annotation test.")
    d.add_heading("1. Introduction", level=1)
    d.add_paragraph("See Figure 7 for missing target and citation [99].")
    d.add_heading("References", level=1)
    d.add_paragraph("[1] Author (2025). Title. Conf.")
    buf = io.BytesIO()
    d.save(buf)
    docx_bytes = buf.getvalue()
    orig_hash = hashlib.sha256(docx_bytes).hexdigest()

    # Second document (PDF) for cross-document & format-rejection checks
    pdf_doc = pymupdf.open()
    pdf_page = pdf_doc.new_page()
    pdf_page.insert_text((72, 72), f"PDF paper {slug}")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    up1 = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"review_{slug}.docx", docx_bytes, DOCX_MIME)},
    )
    assert up1.status_code == 201
    doc1_id = up1.json()["id"]

    up2 = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"other_{slug}.pdf", pdf_bytes, "application/pdf")},
    )
    assert up2.status_code == 201
    doc2_id = up2.json()["id"]

    try:
        # PDF rejected for DOCX annotation endpoint
        bad_fmt = client.post(f"/api/v1/documents/{doc2_id}/annotations/docx")
        assert bad_fmt.status_code == 400

        # Run Phase 3 analysis on DOCX
        an = client.post(f"/api/v1/documents/{doc1_id}/analyze")
        assert an.status_code == 201

        # Generate reviewed DOCX
        gen = client.post(f"/api/v1/documents/{doc1_id}/annotations/docx")
        assert gen.status_code == 201, gen.text
        art = gen.json()
        art_id = art["id"]
        assert art["status"] == "COMPLETED"
        assert art["download_filename"] == f"review_{slug}_reviewed.docx"
        assert art["applied_count"] >= 1

        # Verify annotations & skipped endpoints
        ann_res = client.get(f"/api/v1/documents/{doc1_id}/annotations")
        assert ann_res.status_code == 200
        assert ann_res.json()["total"] == art["applied_count"] + art["skipped_count"]

        skip_res = client.get(f"/api/v1/documents/{doc1_id}/annotations/skipped")
        assert skip_res.status_code == 200

        # Download reviewed DOCX and verify comments.xml + original preservation
        dl = client.get(f"/api/v1/documents/{doc1_id}/artifacts/{art_id}/download")
        assert dl.status_code == 200
        assert "attachment" in dl.headers.get("content-disposition", "")
        reopened = Document(io.BytesIO(dl.content))
        assert len(reopened.paragraphs) >= 4
        with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
            assert "word/comments.xml" in zf.namelist()

        # Verify original file byte-for-byte unchanged
        stored_orig = StorageService().read_original_bytes(f"{doc1_id}.docx")
        assert stored_orig is not None
        assert hashlib.sha256(stored_orig).hexdigest() == orig_hash

        # Cross-document access rejected
        cross = client.get(f"/api/v1/documents/{doc2_id}/artifacts/{art_id}/download")
        assert cross.status_code == 404
    finally:
        client.delete(f"/api/v1/documents/{doc1_id}")
        client.delete(f"/api/v1/documents/{doc2_id}")


def test_annotated_pdf_api_live_postgres_download_and_security() -> None:
    _ensure_postgres_or_skip()
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    pdf_doc = pymupdf.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((72, 80), "Abstract")
    p1.insert_text((72, 110), f"Short abstract for PDF annotation test {slug}.")
    p1.insert_text((72, 150), "1. Introduction")
    p1.insert_text((72, 180), "See Figure 8 for missing target and citation [88].")
    p1.insert_text((72, 220), "References")
    p1.insert_text((72, 250), "[1] Author (2025). Title. Conf.")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()
    orig_pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()

    d = Document()
    d.add_paragraph("Other DOCX document")
    dbuf = io.BytesIO()
    d.save(dbuf)
    docx_bytes = dbuf.getvalue()

    up_pdf = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"manuscript_{slug}.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    pdf_id = up_pdf.json()["id"]

    up_docx = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"other_{slug}.docx", docx_bytes, DOCX_MIME)},
    )
    assert up_docx.status_code == 201
    docx_id = up_docx.json()["id"]

    try:
        # DOCX rejected for PDF annotation endpoint
        bad_fmt = client.post(f"/api/v1/documents/{docx_id}/annotations/pdf")
        assert bad_fmt.status_code == 400

        # Run Phase 3 analysis on PDF
        an = client.post(f"/api/v1/documents/{pdf_id}/analyze")
        assert an.status_code == 201

        # Generate reviewed PDF
        gen = client.post(f"/api/v1/documents/{pdf_id}/annotations/pdf")
        assert gen.status_code == 201, gen.text
        art = gen.json()
        art_id = art["id"]
        assert art["artifact_type"] == "ANNOTATED_PDF"
        assert art["status"] == "COMPLETED"
        assert art["download_filename"] == f"manuscript_{slug}_reviewed.pdf"
        assert art["applied_count"] >= 1

        # Verify PDF annotation listing & skipped listing
        ann_pdf = client.get(f"/api/v1/documents/{pdf_id}/annotations/pdf")
        assert ann_pdf.status_code == 200
        assert ann_pdf.json()["total"] == art["applied_count"] + art["skipped_count"]
        applied_items = [i for i in ann_pdf.json()["items"] if i["annotation_status"] == "APPLIED"]
        assert len(applied_items) >= 1
        assert applied_items[0]["page_number"] == 1
        assert applied_items[0]["bbox"] is not None

        skip_res = client.get(
            f"/api/v1/documents/{pdf_id}/annotations/skipped?artifact_type=ANNOTATED_PDF"
        )
        assert skip_res.status_code == 200

        # Download reviewed PDF and verify PyMuPDF highlight annotations & original preservation
        dl = client.get(f"/api/v1/documents/{pdf_id}/artifacts/{art_id}/download")
        assert dl.status_code == 200
        assert dl.headers.get("content-type", "").startswith("application/pdf")
        assert "attachment" in dl.headers.get("content-disposition", "")

        reopened = pymupdf.open(stream=dl.content, filetype="pdf")
        try:
            assert reopened.page_count == 1
            page = reopened.load_page(0)
            annots = list(page.annots() or [])
            assert len(annots) >= 1
            assert any(a.type and a.type[0] == 8 for a in annots)
            assert any("PaperReady AI" == (a.info or {}).get("title") for a in annots)
        finally:
            reopened.close()

        # Verify original PDF byte-for-byte unchanged
        stored_orig = StorageService().read_original_bytes(f"{pdf_id}.pdf")
        assert stored_orig is not None
        assert hashlib.sha256(stored_orig).hexdigest() == orig_pdf_hash

        # Cross-document access rejected
        cross = client.get(f"/api/v1/documents/{docx_id}/artifacts/{art_id}/download")
        assert cross.status_code == 404
    finally:
        client.delete(f"/api/v1/documents/{pdf_id}")
        client.delete(f"/api/v1/documents/{docx_id}")
