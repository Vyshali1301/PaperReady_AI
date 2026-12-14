import io
import uuid

from docx import Document
from fastapi.testclient import TestClient
import pytest

from app.database.session import check_database_connection
from app.main import app

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_anchors_api_live_postgres_and_ownership_protection() -> None:
    _ensure_postgres_or_skip()
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    def _make_docx(marker: str) -> bytes:
        d = Document()
        d.core_properties.title = f"Anchor Paper {marker}"
        d.core_properties.author = "Anchor Author"
        d.add_heading("Abstract", level=1)
        d.add_paragraph(f"This abstract for {marker} tests anchoring [1].")
        d.add_heading("1. Introduction", level=1)
        d.add_paragraph(f"See Figure 9 for details in {marker}.")
        d.add_heading("References", level=1)
        d.add_paragraph("[1] Author (2025). Title.")
        buf = io.BytesIO()
        d.save(buf)
        return buf.getvalue()

    up1 = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"anchor1_{slug}.docx", _make_docx(f"doc1-{slug}"), DOCX_MIME)},
    )
    assert up1.status_code == 201
    doc1_id = up1.json()["id"]

    up2 = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"anchor2_{slug}.docx", _make_docx(f"doc2-{slug}"), DOCX_MIME)},
    )
    assert up2.status_code == 201
    doc2_id = up2.json()["id"]

    try:
        an1 = client.post(f"/api/v1/documents/{doc1_id}/analyze")
        assert an1.status_code == 201

        anchors_res = client.get(f"/api/v1/documents/{doc1_id}/anchors")
        assert anchors_res.status_code == 200
        body = anchors_res.json()
        assert body["total"] >= 1
        first_anchor = body["items"][0]
        anchor_id = first_anchor["id"]
        finding_id = first_anchor["finding_id"]

        # Retrieve single anchor & by finding_id
        assert client.get(f"/api/v1/documents/{doc1_id}/anchors/{anchor_id}").status_code == 200
        f_res = client.get(f"/api/v1/documents/{doc1_id}/findings/{finding_id}/anchors")
        assert f_res.status_code == 200
        assert len(f_res.json()) >= 1

        # Cross-document ownership check: doc2 cannot access doc1's anchor
        cross = client.get(f"/api/v1/documents/{doc2_id}/anchors/{anchor_id}")
        assert cross.status_code == 404
    finally:
        client.delete(f"/api/v1/documents/{doc1_id}")
        client.delete(f"/api/v1/documents/{doc2_id}")
