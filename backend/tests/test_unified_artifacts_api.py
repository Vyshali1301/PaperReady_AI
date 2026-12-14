import hashlib
import io
import uuid

from docx import Document
from fastapi.testclient import TestClient
import pymupdf
import pytest

from app.core.exceptions import AppError
from app.database.session import check_database_connection
from app.main import app
from app.models.annotation import ArtifactStatus, GeneratedArtifact
from app.services.annotation_service import transition_artifact_status
from app.services.storage_service import StorageService

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_artifact_lifecycle_state_transitions_and_path_traversal_guard() -> None:
    art = GeneratedArtifact(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        artifact_type="ANNOTATED_PDF",
        status=ArtifactStatus.PENDING.value,
        version_number=1,
        download_filename="paper_reviewed.pdf",
    )
    transition_artifact_status(art, ArtifactStatus.GENERATING.value)
    assert art.status == ArtifactStatus.GENERATING.value

    transition_artifact_status(art, ArtifactStatus.COMPLETED.value)
    assert art.status == ArtifactStatus.COMPLETED.value
    assert art.completed_at is not None

    # Terminal COMPLETED cannot transition to FAILED
    with pytest.raises(ValueError):
        transition_artifact_status(art, ArtifactStatus.FAILED.value, error_message="err")

    # Storage path traversal rejected
    storage = StorageService()
    with pytest.raises(AppError):
        storage.read_processed_bytes("../originals/secret.docx")


def test_unified_generation_versioning_summary_and_failure_isolation() -> None:
    _ensure_postgres_or_skip()
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    # Build DOCX + PDF
    d = Document()
    d.add_heading("Abstract", level=1)
    d.add_paragraph("Short abstract.")
    d.add_heading("1. Introduction", level=1)
    d.add_paragraph("See Figure 9 for missing target and citation [77].")
    d.add_heading("References", level=1)
    d.add_paragraph("[1] Author (2025). Title. Conf.")
    dbuf = io.BytesIO()
    d.save(dbuf)
    docx_bytes = dbuf.getvalue()
    docx_hash = hashlib.sha256(docx_bytes).hexdigest()

    pdf_doc = pymupdf.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((72, 80), "Abstract")
    p1.insert_text((72, 110), "Short PDF abstract.")
    p1.insert_text((72, 150), "1. Introduction")
    p1.insert_text((72, 180), "See Figure 6 for missing target and citation [66].")
    p1.insert_text((72, 220), "References")
    p1.insert_text((72, 250), "[1] Author (2025). Title. Conf.")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()
    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()

    up_docx = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"paper {slug}.docx", docx_bytes, DOCX_MIME)},
    )
    assert up_docx.status_code == 201
    docx_id = up_docx.json()["id"]

    up_pdf = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"paper {slug}.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    pdf_id = up_pdf.json()["id"]

    try:
        assert client.post(f"/api/v1/documents/{docx_id}/analyze").status_code == 201
        assert client.post(f"/api/v1/documents/{pdf_id}/analyze").status_code == 201

        # 1. Unified endpoint generates DOCX v1
        g_docx_1 = client.post(f"/api/v1/documents/{docx_id}/annotations/generate")
        assert g_docx_1.status_code == 201, g_docx_1.text
        v1 = g_docx_1.json()
        assert v1["artifact_type"] == "ANNOTATED_DOCX"
        assert v1["status"] == "COMPLETED"
        assert v1["version_number"] == 1
        assert v1["completed_at"] is not None
        assert v1["download_filename"] == f"paper_{slug}_reviewed.docx"

        # 2. Repeated request without force_regenerate returns existing v1 (no duplicate)
        g_docx_dup = client.post(f"/api/v1/documents/{docx_id}/annotations/generate")
        assert g_docx_dup.status_code == 201
        assert g_docx_dup.json()["id"] == v1["id"]
        assert g_docx_dup.json()["version_number"] == 1

        # 3. Regeneration with force_regenerate=True creates v2 while preserving v1
        g_docx_2 = client.post(
            f"/api/v1/documents/{docx_id}/annotations/generate",
            json={"force_regenerate": True},
        )
        assert g_docx_2.status_code == 201
        v2 = g_docx_2.json()
        assert v2["id"] != v1["id"]
        assert v2["version_number"] == 2
        assert v2["status"] == "COMPLETED"

        # 4. Unified artifact listing returns both versions
        arts = client.get(f"/api/v1/documents/{docx_id}/artifacts")
        assert arts.status_code == 200
        assert arts.json()["total"] == 2
        assert [i["version_number"] for i in arts.json()["items"]] == [2, 1]

        # 5. Unified endpoint generates PDF v1 + summary & per-artifact annotations
        g_pdf = client.post(f"/api/v1/documents/{pdf_id}/annotations/generate")
        assert g_pdf.status_code == 201
        pdf_art = g_pdf.json()
        assert pdf_art["artifact_type"] == "ANNOTATED_PDF"
        assert pdf_art["version_number"] == 1
        assert pdf_art["download_filename"] == f"paper_{slug}_reviewed.pdf"

        summary_res = client.get(
            f"/api/v1/documents/{pdf_id}/artifacts/{pdf_art['id']}/summary"
        )
        assert summary_res.status_code == 200
        summary = summary_res.json()
        assert summary["artifact_id"] == pdf_art["id"]
        assert summary["applied_count"] == pdf_art["applied_count"]
        assert summary["skipped_count"] == pdf_art["skipped_count"]
        assert summary["total_eligible_findings"] == summary["applied_count"] + summary["skipped_count"]
        assert isinstance(summary["counts_by_status"], dict)
        assert isinstance(summary["counts_by_severity"], dict)
        assert isinstance(summary["counts_by_module"], dict)

        art_anns = client.get(
            f"/api/v1/documents/{pdf_id}/artifacts/{pdf_art['id']}/annotations"
        )
        assert art_anns.status_code == 200
        assert art_anns.json()["total"] == summary["total_eligible_findings"]

        art_skip = client.get(
            f"/api/v1/documents/{pdf_id}/artifacts/{pdf_art['id']}/annotations/skipped"
        )
        assert art_skip.status_code == 200
        assert art_skip.json()["total"] == summary["skipped_count"]

        # 6. Cross-document access rejected on summary & artifact annotations
        assert (
            client.get(
                f"/api/v1/documents/{docx_id}/artifacts/{pdf_art['id']}/summary"
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/documents/{docx_id}/artifacts/{pdf_art['id']}/annotations"
            ).status_code
            == 404
        )

        # 7. Verify MIME types and original file preservation
        dl_docx = client.get(f"/api/v1/documents/{docx_id}/artifacts/{v1['id']}/download")
        assert dl_docx.status_code == 200
        assert dl_docx.headers["content-type"].startswith(DOCX_MIME)
        Document(io.BytesIO(dl_docx.content))

        dl_pdf = client.get(f"/api/v1/documents/{pdf_id}/artifacts/{pdf_art['id']}/download")
        assert dl_pdf.status_code == 200
        assert dl_pdf.headers["content-type"].startswith("application/pdf")
        reopened_pdf = pymupdf.open(stream=dl_pdf.content, filetype="pdf")
        reopened_pdf.close()

        storage = StorageService()
        assert hashlib.sha256(storage.read_original_bytes(f"{docx_id}.docx") or b"").hexdigest() == docx_hash
        assert hashlib.sha256(storage.read_original_bytes(f"{pdf_id}.pdf") or b"").hexdigest() == pdf_hash
    finally:
        client.delete(f"/api/v1/documents/{docx_id}")
        client.delete(f"/api/v1/documents/{pdf_id}")
