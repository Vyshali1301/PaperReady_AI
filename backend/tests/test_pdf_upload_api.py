import hashlib
import uuid

from fastapi.testclient import TestClient
import pymupdf
import pytest

from app.database.session import check_database_connection
from app.main import app
from app.services.storage_service import StorageService


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_pdf_upload_pages_analysis_anchors_and_preservation() -> None:
    _ensure_postgres_or_skip()
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    doc = pymupdf.open()
    doc.set_metadata({"title": f"Seven Page PDF {slug}", "author": "Test PDF Author"})
    pages_text = [
        f"Abstract\nThis paper {slug} evaluates PDF compliance pipelines.",
        "1. Introduction\nBackground work [1]. See Figure 4 for architecture.",
        "2. Related Work\nPrior approaches.",
        "3. Methodology\nSystem design.",
        "4. Results\nEmpirical evaluation.",
        "5. Conclusion\nConcluding remarks.",
        "References\n[1] Smith, A. (2025). Study. Conf.",
    ]
    for txt in pages_text:
        p = doc.new_page()
        p.insert_text((72, 72), txt, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()

    expected_hash = hashlib.sha256(pdf_bytes).hexdigest()

    up = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"paper_{slug}.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    body = up.json()
    doc_id = body["id"]
    assert body["file_extension"] == ".pdf"
    assert body["page_count"] == 7
    assert body["is_scanned"] is False
    assert body["file_hash"] == expected_hash

    try:
        # Verify original bytes preserved
        stored = StorageService().read_original_bytes(f"{doc_id}.pdf")
        assert stored == pdf_bytes

        # Verify /pages endpoint
        pages_res = client.get(f"/api/v1/documents/{doc_id}/pages")
        assert pages_res.status_code == 200
        p_body = pages_res.json()
        assert p_body["page_count"] == 7
        assert len(p_body["pages"]) == 7
        assert p_body["ocr_available"] is False

        # Trigger Phase 3 analysis & verify PDF anchors
        an = client.post(f"/api/v1/documents/{doc_id}/analyze")
        assert an.status_code == 201, an.text

        anchors = client.get(f"/api/v1/documents/{doc_id}/anchors")
        assert anchors.status_code == 200
        assert anchors.json()["total"] >= 1
    finally:
        del_res = client.delete(f"/api/v1/documents/{doc_id}")
        assert del_res.status_code == 200
