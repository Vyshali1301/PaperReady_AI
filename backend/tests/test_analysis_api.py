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
def isolated_analysis_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_db = InMemoryDocumentSession()
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path / "storage"))

    def override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


def test_analysis_api_full_lifecycle(isolated_analysis_client: TestClient) -> None:
    client = isolated_analysis_client
    payload = build_docx_bytes(
        title="Modular Paper Analysis",
        author="A. Researcher",
        headings=[
            ("Abstract", 1),
            ("1. Introduction", 1),
            ("2. Methodology", 1),
            ("3. Results", 1),
            ("4. Conclusion", 1),
            ("References", 1),
        ],
        paragraphs=[
            "This paper evaluates manuscript structure [1]. See Table 1.",
            "Table 1: Summary of results.",
            "[1] Researcher, A. (2024). Sample Paper. Conf.",
        ],
        table_rows=[["Metric", "Value"], ["Accuracy", "0.95"]],
    )

    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("paper.docx", payload, DOCX_MIME)},
    )
    assert up_res.status_code == 201
    doc_id = up_res.json()["id"]

    # Before analysis exists -> 404
    assert client.get(f"/api/v1/documents/{doc_id}/analysis").status_code == 404

    # Trigger analysis
    run_res = client.post(f"/api/v1/documents/{doc_id}/analyze")
    assert run_res.status_code == 201
    body = run_res.json()
    assert body["status"] == "COMPLETED"
    assert body["document_id"] == doc_id
    assert len(body["findings"]) > 0

    # Retrieve all sub-endpoints
    assert client.get(f"/api/v1/documents/{doc_id}/analysis").status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/analysis/status").json()["status"] == "COMPLETED"
    assert client.get(f"/api/v1/documents/{doc_id}/analysis/sections").status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/analysis/figures-tables").status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/analysis/cross-references").status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/analysis/citations").status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/analysis/writing-risk").status_code == 200

    # Re-running analysis creates a new completed analysis cleanly
    rerun_res = client.post(f"/api/v1/documents/{doc_id}/analyze")
    assert rerun_res.status_code == 201


def test_analysis_api_error_handling(isolated_analysis_client: TestClient) -> None:
    client = isolated_analysis_client
    assert client.post(f"/api/v1/documents/{uuid.uuid4()}/analyze").status_code == 404
    assert client.get("/api/v1/documents/not-a-uuid/analysis").status_code == 422
