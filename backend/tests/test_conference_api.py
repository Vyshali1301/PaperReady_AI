import uuid

from fastapi.testclient import TestClient
import httpx
import pytest

from app.database.session import check_database_connection, get_session_factory
from app.main import app
from app.services.conference_service import run_edition_extraction


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_conference_api_and_live_postgres_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    _ensure_postgres_or_skip()

    # Patch URL resolver so conference registration/extraction works offline with controlled fixtures
    monkeypatch.setattr(
        "app.modules.conference.url_security.default_dns_resolver",
        lambda _host, _port: ["93.184.216.34"],
    )

    client = TestClient(app)
    unique_slug = uuid.uuid4().hex[:8]
    conf_url = f"https://conf-{unique_slug}.example.org/"

    # 1. Create conference + initial edition
    create_res = client.post(
        "/api/v1/conferences",
        json={
            "name": f"Test Conf {unique_slug}",
            "acronym": "TC",
            "official_url": conf_url,
            "year": 2026,
            "edition_label": "2026",
            "location": "Virtual",
        },
    )
    assert create_res.status_code == 201, create_res.text
    conf_data = create_res.json()
    conf_id = conf_data["id"]
    edition_id = conf_data["editions"][0]["id"]

    try:
        # 2. Duplicate conference URL rejected (409)
        dup_res = client.post(
            "/api/v1/conferences",
            json={"name": "Dup", "official_url": conf_url},
        )
        assert dup_res.status_code == 409

        # 3. List, read, update conference & edition
        assert client.get("/api/v1/conferences").status_code == 200
        assert client.get(f"/api/v1/conferences/{conf_id}").status_code == 200
        assert client.patch(f"/api/v1/conferences/{conf_id}", json={"acronym": "TC26"}).json()["acronym"] == "TC26"
        assert client.get(f"/api/v1/conferences/{conf_id}/editions/{edition_id}").status_code == 200

        # 4. Run initial extraction against controlled MockTransport
        html_v1 = """
        <html><head><title>TC 2026 Home</title></head><body>
          <a href="/dates">Important Dates</a>
          <p>Papers may be up to 8 pages in double-column format.</p>
          <p>Double-blind review via OpenReview.</p>
        </body></html>
        """
        dates_v1 = """
        <html><head><title>TC 2026 Dates</title></head><body>
          <p>Paper submission deadline: December 20, 2026 at 23:59 AoE</p>
        </body></html>
        """

        def handler_v1(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/dates":
                return httpx.Response(200, headers={"Content-Type": "text/html"}, text=dates_v1)
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html_v1)

        with get_session_factory()() as db:
            with httpx.Client(transport=httpx.MockTransport(handler_v1)) as mock_http:
                run1 = run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(edition_id),
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )
                assert run1.status == "COMPLETED"
                assert run1.run_number == 1

        # 5. Query requirements, filter, detail, sources, summary
        reqs_res = client.get(f"/api/v1/conferences/{conf_id}/editions/{edition_id}/requirements")
        assert reqs_res.status_code == 200
        reqs = reqs_res.json()
        assert len(reqs) >= 3
        assert all(len(r["evidence_items"]) >= 1 for r in reqs)

        req_id = reqs[0]["id"]
        assert client.get(
            f"/api/v1/conferences/{conf_id}/editions/{edition_id}/requirements/{req_id}"
        ).status_code == 200
        assert client.get(
            f"/api/v1/conferences/{conf_id}/editions/{edition_id}/requirements?category=deadline"
        ).status_code == 200
        assert len(client.get(f"/api/v1/conferences/{conf_id}/editions/{edition_id}/sources").json()) == 2
        summary = client.get(f"/api/v1/conferences/{conf_id}/editions/{edition_id}/summary").json()
        assert len(summary["important_dates"]) >= 1

        # 6. Failed refresh must NOT wipe previously verified requirements
        def handler_fail(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(503)

        with get_session_factory()() as db:
            with httpx.Client(transport=httpx.MockTransport(handler_fail)) as mock_http:
                run2 = run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(edition_id),
                    is_refresh=True,
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )
                assert run2.status == "FAILED"

        reqs_after_fail = client.get(
            f"/api/v1/conferences/{conf_id}/editions/{edition_id}/requirements"
        ).json()
        assert len(reqs_after_fail) == len(reqs)

        # 7. Partial refresh (homepage succeeds with 10 pages, /dates fails with 500)
        #    -> updates homepage requirement while preserving deadline from /dates!
        html_v2 = """
        <html><head><title>TC 2026 Home</title></head><body>
          <a href="/dates">Important Dates</a>
          <p>Papers may be up to 10 pages in double-column format.</p>
        </body></html>
        """

        def handler_partial(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/dates":
                return httpx.Response(500)
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html_v2)

        with get_session_factory()() as db:
            with httpx.Client(transport=httpx.MockTransport(handler_partial)) as mock_http:
                run3 = run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(edition_id),
                    is_refresh=True,
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )
                assert run3.status == "PARTIAL"

        reqs_after_partial = client.get(
            f"/api/v1/conferences/{conf_id}/editions/{edition_id}/requirements"
        ).json()
        assert any(r["category"] == "deadline" for r in reqs_after_partial)
        assert any(
            r["requirement_key"] == "max_page_count" and r["normalized_value"]["max_pages"] == 10
            for r in reqs_after_partial
        )

        # Historical requirements preserved when include_history=true
        hist_reqs = client.get(
            f"/api/v1/conferences/{conf_id}/editions/{edition_id}/requirements?include_history=true"
        ).json()
        assert len(hist_reqs) > len(reqs_after_partial)
        assert len(client.get(f"/api/v1/conferences/{conf_id}/editions/{edition_id}/extractions").json()) == 3

        # 8. Missing IDs return 404 / 422
        assert client.get(f"/api/v1/conferences/{uuid.uuid4()}").status_code == 404
        assert client.get("/api/v1/conferences/bad-uuid").status_code == 422
    finally:
        # 9. Cascade delete cleans up conference + all editions/sources/runs/requirements/evidence
        del_res = client.delete(f"/api/v1/conferences/{conf_id}")
        assert del_res.status_code == 200
        assert client.get(f"/api/v1/conferences/{conf_id}").status_code == 404
