import io
import uuid

from docx import Document
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database.session import check_database_connection, get_session_factory
from app.main import app
from app.models.compliance import AssessmentRunStatus, ComplianceAssessment
from app.models.conference import ConferenceRequirement
from app.models.research_document import ProcessingStatus, ResearchDocument
from app.services.conference_service import run_edition_extraction

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_compliance_assessment_live_postgres_lifecycle_and_comparison(monkeypatch: pytest.MonkeyPatch) -> None:
    _ensure_postgres_or_skip()

    monkeypatch.setattr(
        "app.modules.conference.url_security.default_dns_resolver",
        lambda _host, _port: ["93.184.216.34"],
    )

    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]
    conf_url = f"https://comp-{slug}.example.org/"

    # 1. Upload & analyze a DOCX manuscript (Abstract = 12 words, author="Test Author")
    doc = Document()
    doc.core_properties.title = "Compliance Test Paper"
    doc.core_properties.author = "Test Author"
    for heading, body in [
        ("Abstract", "This concise abstract summarizes our deterministic compliance evaluation system clearly for readers."),
        ("1. Introduction", "Introduction text [1]."),
        ("2. Methodology", "Methodology text."),
        ("3. Results", "Results text."),
        ("4. Conclusion", "Conclusion text."),
        ("References", "[1] Doe, J. (2024). Study. Conf."),
    ]:
        doc.add_heading(heading, level=1)
        doc.add_paragraph(body)
    buf = io.BytesIO()
    doc.save(buf)
    docx_bytes = buf.getvalue()
    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"comp_{slug}.docx", docx_bytes, DOCX_MIME)},
    )
    assert up_res.status_code == 201, up_res.text
    doc_id = up_res.json()["id"]

    an_res = client.post(f"/api/v1/documents/{doc_id}/analyze")
    assert an_res.status_code == 201, an_res.text

    # 2. Register conference + extract v1 requirements (abstract <= 250, DOCX accepted)
    conf_res = client.post(
        "/api/v1/conferences",
        json={
            "name": f"CompConf {slug}",
            "acronym": "CC",
            "official_url": conf_url,
            "year": 2026,
            "edition_label": "2026",
        },
    )
    assert conf_res.status_code == 201, conf_res.text
    conf_id = conf_res.json()["id"]
    edition_id = conf_res.json()["editions"][0]["id"]

    try:
        html_v1 = """
        <html><head><title>CC 2026</title></head><body>
          <p>Abstract must be at most 250 words.</p>
          <p>Submit manuscripts in DOCX or PDF format.</p>
          <p>Papers may be up to 8 pages.</p>
        </body></html>
        """
        with get_session_factory()() as db:
            with httpx.Client(
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(200, headers={"Content-Type": "text/html"}, text=html_v1)
                )
            ) as mock_http:
                run1 = run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(edition_id),
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )
                assert run1.status == "COMPLETED"

        # 3. Create Assessment 1 (baseline)
        a1_res = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": doc_id, "conference_id": conf_id, "edition_id": edition_id},
        )
        assert a1_res.status_code == 201, a1_res.text
        a1 = a1_res.json()
        a1_id = a1["id"]
        assert a1["status"] == "COMPLETED"
        assert a1["readiness"]["overall_category"] == "READY_WITH_LIMITATIONS"

        # 4. Verify all GET endpoints
        assert client.get(f"/api/v1/compliance/assessments?document_id={doc_id}").json()["total"] == 1
        assert client.get(f"/api/v1/compliance/assessments/{a1_id}").status_code == 200
        assert len(client.get(f"/api/v1/compliance/assessments/{a1_id}/findings").json()) >= 3
        assert len(client.get(f"/api/v1/compliance/assessments/{a1_id}/evidence").json()) >= 2
        assert client.get(f"/api/v1/compliance/assessments/{a1_id}/readiness").json()["overall_category"] == "READY_WITH_LIMITATIONS"
        assert client.get(f"/api/v1/compliance/assessments/{a1_id}/recommendations").status_code == 200
        report = client.get(f"/api/v1/compliance/assessments/{a1_id}/report").json()
        assert report["readiness"]["overall_category"] == "READY_WITH_LIMITATIONS"

        # 5. Refresh conference with stricter abstract limit (10 words) -> triggers ISSUE in Assessment 2
        html_v2 = """
        <html><head><title>CC 2026</title></head><body>
          <p>Abstract must be at most 10 words.</p>
          <p>Submit manuscripts in DOCX or PDF format.</p>
          <p>Papers may be up to 8 pages.</p>
        </body></html>
        """
        with get_session_factory()() as db:
            with httpx.Client(
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(200, headers={"Content-Type": "text/html"}, text=html_v2)
                )
            ) as mock_http:
                run2 = run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(edition_id),
                    is_refresh=True,
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )
                assert run2.status == "COMPLETED"

        a2_res = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": doc_id, "conference_id": conf_id, "edition_id": edition_id},
        )
        assert a2_res.status_code == 201
        a2 = a2_res.json()
        a2_id = a2["id"]
        assert a2["readiness"]["overall_category"] == "NOT_READY"
        assert len(a2["recommendations"]) >= 1

        # Historical Assessment 1 snapshot must remain unchanged!
        a1_recheck = client.get(f"/api/v1/compliance/assessments/{a1_id}").json()
        assert a1_recheck["readiness"]["overall_category"] == "READY_WITH_LIMITATIONS"

        # 6. Compare Assessment 1 vs Assessment 2
        cmp_res = client.get(f"/api/v1/compliance/assessments/compare?baseline_id={a1_id}&target_id={a2_id}")
        assert cmp_res.status_code == 200, cmp_res.text
        cmp_body = cmp_res.json()
        assert cmp_body["readiness_change"]["changed"] is True
        assert cmp_body["readiness_change"]["baseline_category"] == "READY_WITH_LIMITATIONS"
        assert cmp_body["readiness_change"]["target_category"] == "NOT_READY"
        assert len(cmp_body["changed_statuses"]) >= 1

        # 7. Error handling: missing IDs, invalid UUID
        assert client.get(f"/api/v1/compliance/assessments/{uuid.uuid4()}").status_code == 404
        assert client.get("/api/v1/compliance/assessments/not-a-uuid").status_code == 422
        assert client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": str(uuid.uuid4()), "conference_id": conf_id, "edition_id": edition_id},
        ).status_code == 404
    finally:
        client.delete(f"/api/v1/conferences/{conf_id}")
        client.delete(f"/api/v1/documents/{doc_id}")
        with get_session_factory()() as db:
            remaining = db.execute(
                select(ComplianceAssessment).where(ComplianceAssessment.document_id == uuid.UUID(doc_id))
            ).scalar_one_or_none()
            assert remaining is None


def test_compliance_api_error_cases_and_concurrent_processing_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    _ensure_postgres_or_skip()
    monkeypatch.setattr(
        "app.modules.conference.url_security.default_dns_resolver",
        lambda _host, _port: ["93.184.216.34"],
    )
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    doc = Document()
    doc.add_heading("Abstract", level=1)
    doc.add_paragraph("Short abstract for error case testing.")
    buf = io.BytesIO()
    doc.save(buf)

    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"err_{slug}.docx", buf.getvalue(), DOCX_MIME)},
    )
    assert up_res.status_code == 201
    doc_id = up_res.json()["id"]

    conf_res = client.post(
        "/api/v1/conferences",
        json={
            "name": f"ErrConf {slug}",
            "acronym": "EC",
            "official_url": f"https://err-{slug}.example.org/",
            "year": 2026,
            "edition_label": "2026",
        },
    )
    assert conf_res.status_code == 201
    conf_id = conf_res.json()["id"]
    edition_id = conf_res.json()["editions"][0]["id"]

    try:
        # 1. Extracted document without Phase 3 analysis -> 400 document_analysis_required
        no_an_res = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": doc_id, "conference_id": conf_id, "edition_id": edition_id},
        )
        assert no_an_res.status_code == 400
        assert "document_analysis_required" in no_an_res.text

        # 2. Unextracted document -> 400 document_not_extracted
        with get_session_factory()() as db:
            db_doc = db.get(ResearchDocument, uuid.UUID(doc_id))
            assert db_doc is not None
            db_doc.processing_status = ProcessingStatus.UPLOADED.value
            db.commit()

        unext_res = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": doc_id, "conference_id": conf_id, "edition_id": edition_id},
        )
        assert unext_res.status_code == 400
        assert "document_not_extracted" in unext_res.text

        # Restore EXTRACTED and run Phase 3 analysis
        with get_session_factory()() as db:
            db_doc = db.get(ResearchDocument, uuid.UUID(doc_id))
            assert db_doc is not None
            db_doc.processing_status = ProcessingStatus.EXTRACTED.value
            db.commit()

        an_res = client.post(f"/api/v1/documents/{doc_id}/analyze")
        assert an_res.status_code == 201
        analysis_id = an_res.json()["id"]

        # 3. Duplicate PROCESSING guard: API returns 409 and DB partial unique index rejects second PROCESSING row
        with get_session_factory()() as db:
            proc_row = ComplianceAssessment(
                id=uuid.uuid4(),
                document_id=uuid.UUID(doc_id),
                document_analysis_id=uuid.UUID(analysis_id),
                conference_id=uuid.UUID(conf_id),
                edition_id=uuid.UUID(edition_id),
                rule_version="phase5-v1",
                status=AssessmentRunStatus.PROCESSING.value,
            )
            db.add(proc_row)
            db.commit()

        dup_res = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": doc_id, "conference_id": conf_id, "edition_id": edition_id},
        )
        assert dup_res.status_code == 409
        assert "assessment_in_progress" in dup_res.text

        with get_session_factory()() as db2:
            dup_db_row = ComplianceAssessment(
                id=uuid.uuid4(),
                document_id=uuid.UUID(doc_id),
                document_analysis_id=uuid.UUID(analysis_id),
                conference_id=uuid.UUID(conf_id),
                edition_id=uuid.UUID(edition_id),
                rule_version="phase5-v1",
                status=AssessmentRunStatus.PROCESSING.value,
            )
            db2.add(dup_db_row)
            with pytest.raises(IntegrityError):
                db2.commit()
            db2.rollback()
    finally:
        client.delete(f"/api/v1/conferences/{conf_id}")
        client.delete(f"/api/v1/documents/{doc_id}")
