import hashlib
import io
import uuid
import zipfile

from docx import Document
from fastapi.testclient import TestClient
import httpx
import pymupdf
import pytest

from app.database.session import check_database_connection, get_session_factory
from app.main import app
from app.services.anchor_service import _extract_finding_excerpt_and_hints
from app.services.conference_service import run_edition_extraction
from app.services.storage_service import StorageService

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_module_excerpt_and_report_only_extraction_rules() -> None:
    # Module 3: citation with (para N) suffix
    ex, sec, p_hint, rep = _extract_finding_excerpt_and_hints(
        {
            "module_name": "citations",
            "finding_id": "cite-unmatched-in-text",
            "evidence": ["[99] (para 4)"],
            "location": "1. Introduction",
        }
    )
    assert ex == "[99]"
    assert sec == "1. Introduction"
    assert p_hint == 4
    assert rep is False

    # Module 2: cross_references with paragraph N location
    ex2, _, p_hint2, rep2 = _extract_finding_excerpt_and_hints(
        {
            "module_name": "cross_references",
            "finding_id": "xref-missing-targets",
            "evidence": ["Figure 7"],
            "location": "paragraph 2",
        }
    )
    assert ex2 == "Figure 7"
    assert p_hint2 == 2
    assert rep2 is False

    # Module 5: ai_writing skips diagnostic metric strings and keeps real phrase
    ex3, _, _, rep3 = _extract_finding_excerpt_and_hints(
        {
            "module_name": "ai_writing",
            "finding_id": "ai-writing-risk-indicators",
            "evidence": ["Mean length=12.0", "In conclusion, it is important to note that"],
            "location": "Document Body",
        }
    )
    assert ex3 == "In conclusion, it is important to note that"
    assert rep3 is False

    # Module 4 / 6: global structure & image_analysis stay report-only
    _, _, _, rep_struct = _extract_finding_excerpt_and_hints(
        {
            "module_name": "structure",
            "finding_id": "struct-missing-core-sections",
            "evidence": ["Missing: Conclusion"],
            "location": "Document",
        }
    )
    assert rep_struct is True

    _, _, _, rep_img = _extract_finding_excerpt_and_hints(
        {
            "module_name": "image_analysis",
            "finding_id": "img-dpi-unsupported",
            "evidence": ["image_1.png"],
            "location": "Figure 1",
        }
    )
    assert rep_img is True


def test_eight_module_integration_docx_and_pdf_live_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ensure_postgres_or_skip()
    monkeypatch.setattr(
        "app.modules.conference.url_security.default_dns_resolver",
        lambda _host, _port: ["93.184.216.34"],
    )
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    # Build DOCX with findings across multiple modules
    d = Document()
    d.core_properties.title = f"Eight Module Test {slug}"
    d.core_properties.author = "Research Author"
    d.add_heading("Abstract", level=1)
    d.add_paragraph(
        "This abstract intentionally exceeds the twenty word conference limit to trigger "
        "a formatting compliance warning across multiple sentences in the abstract section."
    )
    d.add_heading("1. Introduction", level=1)
    d.add_paragraph(
        "It is important to note that our method outperforms baselines. "
        "See Figure 7 for missing target and citation [99]."
    )
    d.add_heading("2. Method", level=1)
    d.add_paragraph("Short.")
    d.add_heading("References", level=1)
    d.add_paragraph("[1] Author (2025). Baseline Study. Conf.")
    dbuf = io.BytesIO()
    d.save(dbuf)
    docx_bytes = dbuf.getvalue()
    docx_hash = hashlib.sha256(docx_bytes).hexdigest()

    # Build PDF with comparable findings
    pdf_doc = pymupdf.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((72, 72), "Abstract")
    p1.insert_text(
        (72, 100),
        "This abstract intentionally exceeds twenty words to trigger abstract limit compliance.",
    )
    p1.insert_text((72, 140), "1. Introduction")
    p1.insert_text(
        (72, 168),
        "It is important to note that Figure 8 and citation [88] are unverified.",
    )
    p1.insert_text((72, 210), "References")
    p1.insert_text((72, 238), "[1] Author (2025). Baseline Study. Conf.")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()
    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()

    up_docx = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"eight_mod_{slug}.docx", docx_bytes, DOCX_MIME)},
    )
    assert up_docx.status_code == 201
    docx_id = up_docx.json()["id"]

    up_pdf = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"eight_mod_{slug}.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    pdf_id = up_pdf.json()["id"]

    conf_id: str | None = None
    try:
        # Create Conference & Edition for Modules 1, 7, 8
        c_res = client.post(
            "/api/v1/conferences",
            json={
                "name": f"StageFConf {slug}",
                "acronym": f"SF{slug[:4]}",
                "official_url": f"https://stagef-{slug}.example.org/",
                "year": 2027,
                "edition_label": "2027",
                "location": "Virtual",
            },
        )
        assert c_res.status_code == 201, c_res.text
        conf_data = c_res.json()
        conf_id = conf_data["id"]
        ed_id = conf_data["editions"][0]["id"]

        # Extract conference requirements (Module 7)
        conf_html = """
        <html><head><title>StageF Conf 2027</title></head><body>
          <p>Abstract must be at most 10 words.</p>
          <p>Submit manuscripts in DOCX or PDF format.</p>
          <p>Papers may be up to 8 pages.</p>
        </body></html>
        """
        with get_session_factory()() as db:
            with httpx.Client(
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(200, headers={"Content-Type": "text/html"}, text=conf_html)
                )
            ) as mock_http:
                ext_run = run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(ed_id),
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )
                assert ext_run.status == "COMPLETED"

        # Run Phase 3 analysis twice to ensure multiple runs do not corrupt/duplicate
        an1 = client.post(f"/api/v1/documents/{docx_id}/analyze")
        assert an1.status_code == 201
        an2 = client.post(f"/api/v1/documents/{docx_id}/analyze")
        assert an2.status_code == 201
        docx_analysis_id = an2.json()["id"]

        an_pdf = client.post(f"/api/v1/documents/{pdf_id}/analyze")
        assert an_pdf.status_code == 201
        pdf_analysis_id = an_pdf.json()["id"]

        # Run Phase 5 compliance assessment on both
        comp_docx = client.post(
            "/api/v1/compliance/assessments",
            json={
                "document_id": docx_id,
                "conference_id": conf_id,
                "edition_id": ed_id,
            },
        )
        assert comp_docx.status_code == 201, comp_docx.text
        docx_assess_id = comp_docx.json()["id"]

        comp_pdf = client.post(
            "/api/v1/compliance/assessments",
            json={
                "document_id": pdf_id,
                "conference_id": conf_id,
                "edition_id": ed_id,
            },
        )
        assert comp_pdf.status_code == 201, comp_pdf.text
        pdf_assess_id = comp_pdf.json()["id"]

        # Generate unified DOCX artifact combining Phase 3 + Phase 5
        gen_docx = client.post(
            f"/api/v1/documents/{docx_id}/annotations/generate",
            json={"analysis_id": docx_analysis_id, "assessment_id": docx_assess_id},
        )
        assert gen_docx.status_code == 201, gen_docx.text
        docx_art = gen_docx.json()
        assert docx_art["status"] == "COMPLETED"
        assert docx_art["applied_count"] >= 2

        by_mod_docx = client.get(
            f"/api/v1/documents/{docx_id}/artifacts/{docx_art['id']}/annotations/by-module"
        )
        assert by_mod_docx.status_code == 200
        mods = by_mod_docx.json()["modules"]
        assert "cross_references" in mods
        assert "citations" in mods
        assert any(
            i["finding_id"] == "xref-missing-targets" and i["annotation_status"] == "APPLIED"
            for i in mods["cross_references"]
        )
        assert any(
            i["finding_id"] == "cite-unmatched-in-text" and i["annotation_status"] == "APPLIED"
            for i in mods["citations"]
        )
        # Global structure/readiness remain report-only (skipped, not forced into highlights)
        if "structure" in mods:
            assert all(
                i["annotation_status"] != "APPLIED"
                for i in mods["structure"]
                if i["finding_id"] == "struct-missing-core-sections"
            )

        # Download DOCX & verify comments.xml
        dl_docx = client.get(f"/api/v1/documents/{docx_id}/artifacts/{docx_art['id']}/download")
        assert dl_docx.status_code == 200
        with zipfile.ZipFile(io.BytesIO(dl_docx.content), "r") as zf:
            assert "word/comments.xml" in zf.namelist()
            comments_xml = zf.read("word/comments.xml").decode("utf-8")
            assert "xref-missing-targets" in comments_xml
            assert "cite-unmatched-in-text" in comments_xml

        # Generate unified PDF artifact & regenerate v2
        gen_pdf_1 = client.post(
            f"/api/v1/documents/{pdf_id}/annotations/generate",
            json={"analysis_id": pdf_analysis_id, "assessment_id": pdf_assess_id},
        )
        assert gen_pdf_1.status_code == 201
        pdf_v1 = gen_pdf_1.json()
        assert pdf_v1["applied_count"] >= 2

        gen_pdf_2 = client.post(
            f"/api/v1/documents/{pdf_id}/annotations/generate",
            json={
                "analysis_id": pdf_analysis_id,
                "assessment_id": pdf_assess_id,
                "force_regenerate": True,
            },
        )
        assert gen_pdf_2.status_code == 201
        pdf_v2 = gen_pdf_2.json()
        assert pdf_v2["version_number"] == 2

        by_mod_pdf = client.get(
            f"/api/v1/documents/{pdf_id}/artifacts/{pdf_v2['id']}/annotations/by-module"
        )
        assert by_mod_pdf.status_code == 200
        pdf_mods = by_mod_pdf.json()["modules"]
        assert any(
            i["finding_id"] == "xref-missing-targets" and i["annotation_status"] == "APPLIED"
            for i in pdf_mods["cross_references"]
        )
        assert any(
            i["finding_id"] == "cite-unmatched-in-text" and i["annotation_status"] == "APPLIED"
            for i in pdf_mods["citations"]
        )

        # Cross-document ownership check
        assert (
            client.get(
                f"/api/v1/documents/{docx_id}/artifacts/{pdf_v2['id']}/annotations/by-module"
            ).status_code
            == 404
        )

        # Original files byte-for-byte unchanged
        storage = StorageService()
        assert hashlib.sha256(storage.read_original_bytes(f"{docx_id}.docx") or b"").hexdigest() == docx_hash
        assert hashlib.sha256(storage.read_original_bytes(f"{pdf_id}.pdf") or b"").hexdigest() == pdf_hash
    finally:
        client.delete(f"/api/v1/documents/{docx_id}")
        client.delete(f"/api/v1/documents/{pdf_id}")
        if conf_id is not None:
            client.delete(f"/api/v1/conferences/{conf_id}")
