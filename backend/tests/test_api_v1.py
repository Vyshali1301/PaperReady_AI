from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_system_status_endpoint_returns_eight_modules() -> None:
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["application"] == "PaperReady AI"
    assert payload["database_engine"] == "postgresql"
    assert len(payload["modules"]) == 8
    assert all(module["status"] == "planned" for module in payload["modules"])
