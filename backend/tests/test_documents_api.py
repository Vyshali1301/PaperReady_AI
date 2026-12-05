from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.config import settings
from app.database.session import get_db
from app.main import app
from tests.conftest import InMemoryDocumentSession, build_docx_bytes

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture
def isolated_api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_db = InMemoryDocumentSession()
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path / "storage"))

    def override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, tmp_path / "storage"
    finally:
        app.dependency_overrides.clear()


def test_document_upload_list_detail_content_and_delete_lifecycle(isolated_api_client) -> None:
    client, storage_dir = isolated_api_client
    payload = build_docx_bytes(
        title="Test Paper",
        author="Researcher",
        headings=[("Abstract", 1)],
        paragraphs=["Paper abstract text."],
        table_rows=[["Col1", "Col2"], ["A", "B"]],
    )

    # 1. Upload
    upload_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("../unsafe/my_paper.docx", payload, DOCX_MIME)},
    )
    assert upload_res.status_code == 201
    uploaded = upload_res.json()
    doc_id = uploaded["id"]
    assert uploaded["original_filename"] == "my_paper.docx"
    assert uploaded["processing_status"] == "EXTRACTED"
    assert "stored_filename" not in uploaded  # internal storage details not exposed
    assert (storage_dir / "originals" / f"{doc_id}.docx").exists()

    # 2. Duplicate hash returns 409
    dup_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("copy.docx", payload, DOCX_MIME)},
    )
    assert dup_res.status_code == 409

    # 3. List documents (excludes extracted_content)
    list_res = client.get("/api/v1/documents?skip=0&limit=10")
    assert list_res.status_code == 200
    list_body = list_res.json()
    assert list_body["total"] == 1
    assert len(list_body["items"]) == 1
    assert "extracted_content" not in list_body["items"][0]

    # 4. Detail endpoint
    detail_res = client.get(f"/api/v1/documents/{doc_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == doc_id

    # 5. Extracted content endpoint
    content_res = client.get(f"/api/v1/documents/{doc_id}/content")
    assert content_res.status_code == 200
    content_body = content_res.json()
    assert content_body["extracted_content"]["structure"]["table_count"] == 1
    assert content_body["extracted_content"]["headings"][0]["text"] == "Abstract"

    # 6. Delete endpoint removes record and file
    del_res = client.delete(f"/api/v1/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert not (storage_dir / "originals" / f"{doc_id}.docx").exists()

    # 7. Missing document returns 404
    missing_res = client.get(f"/api/v1/documents/{doc_id}")
    assert missing_res.status_code == 404


def test_document_upload_rejects_invalid_file(isolated_api_client) -> None:
    client, _ = isolated_api_client
    res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 400


def test_document_endpoint_validates_uuid(isolated_api_client) -> None:
    client, _ = isolated_api_client
    res = client.get("/api/v1/documents/not-a-uuid")
    assert res.status_code == 422

    missing_res = client.get(f"/api/v1/documents/{uuid.uuid4()}")
    assert missing_res.status_code == 404
