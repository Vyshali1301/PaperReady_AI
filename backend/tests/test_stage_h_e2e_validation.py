import hashlib
import io
import time
import uuid
import zipfile

from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient
import httpx
from PIL import Image
import pymupdf
import pytest

from app.database.session import check_database_connection, get_session_factory
from app.main import app
from app.services.conference_service import run_edition_extraction
from app.services.storage_service import StorageService

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _ensure_postgres_or_skip() -> None:
    connected, msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {msg}")


def test_stage_h_docx_and_pdf_full_e2e_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    _ensure_postgres_or_skip()
    monkeypatch.setattr(
        "app.modules.conference.url_security.default_dns_resolver",
        lambda _host, _port: ["93.184.216.34"],
    )
    client = TestClient(app)
    slug = uuid.uuid4().hex[:8]

    # 1. Realistic DOCX fixture with formatting, table, figure/table refs, citations, repeated text
    doc = Document()
    doc.core_properties.title = f"Stage H E2E DOCX {slug}"
    doc.core_properties.author = "Stage H Author"
    doc.add_heading("Abstract", level=1)
    doc.add_paragraph(
        "This abstract exceeds ten words to trigger formatting compliance evaluation."
    )
    doc.add_heading("1. Introduction", level=1)
    p_intro = doc.add_paragraph()
    r1 = p_intro.add_run("Our ")
    r1.bold = True
    r2 = p_intro.add_run("novel method")
    r2.italic = True
    p_intro.add_run(" is shown in Figure 7 and supported by citation [99] and [1].")
    doc.add_heading("2. Methodology", level=1)
    doc.add_paragraph("Repeated phrase alpha. Repeated phrase alpha.")
    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Metric"
    tbl.cell(0, 1).text = "Score"
    tbl.cell(1, 0).text = "F1"
    tbl.cell(1, 1).text = "0.94"
    doc.add_paragraph("Table 1: Evaluation metrics.")
    doc.add_heading("References", level=1)
    doc.add_paragraph("[1] Baseline Author (2025). Study Title. Conf.")
    dbuf = io.BytesIO()
    doc.save(dbuf)
    docx_bytes = dbuf.getvalue()
    docx_hash = hashlib.sha256(docx_bytes).hexdigest()

    # 2. Realistic 8-page PDF fixture (mixed sizes, rotated page, scanned page)
    pdf = pymupdf.open()
    p1 = pdf.new_page(width=595, height=842)
    p1.insert_text((72, 72), "Abstract")
    p1.insert_text(
        (72, 100),
        "This abstract intentionally exceeds ten words for Stage H compliance testing.",
    )
    p2 = pdf.new_page(width=612, height=792)  # Letter size
    p2.insert_text((72, 72), "1. Introduction")
    p2.insert_text((72, 100), "See Figure 8 for missing target and citation [88].")
    p3 = pdf.new_page(width=595, height=842)
    p3.insert_text((72, 72), "2. Methodology")
    p3.insert_text((72, 100), "Repeated term beta and repeated term beta.")
    p4 = pdf.new_page(width=595, height=842)
    p4.insert_text((72, 72), "3. Results")
    p4.insert_text((72, 100), "Rotated page observation.")
    p4.set_rotation(90)
    for page_idx in range(5, 7):
        px = pdf.new_page(width=595, height=842)
        px.insert_text((72, 72), f"{page_idx}. Additional Section")
        px.insert_text((72, 100), "Supplementary narrative content.")
    # Page 7: Scanned / image-only page
    p7 = pdf.new_page(width=595, height=842)
    img = Image.new("RGB", (200, 200), color=(210, 210, 210))
    ibuf = io.BytesIO()
    img.save(ibuf, format="PNG")
    p7.insert_image(pymupdf.Rect(50, 50, 300, 300), stream=ibuf.getvalue())
    # Page 8: References
    p8 = pdf.new_page(width=595, height=842)
    p8.insert_text((72, 72), "References")
    p8.insert_text((72, 100), "[1] Baseline Author (2025). Study Title. Conf.")
    pdf_bytes = pdf.tobytes()
    pdf.close()
    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()

    up_docx = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"stageh_{slug}.docx", docx_bytes, DOCX_MIME)},
    )
    assert up_docx.status_code == 201
    docx_id = up_docx.json()["id"]

    t0 = time.perf_counter()
    up_pdf = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"stageh_{slug}.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    pdf_id = up_pdf.json()["id"]
    pdf_upload_sec = time.perf_counter() - t0
    assert pdf_upload_sec >= 0.0

    # Verify scanned page detection on /pages
    pages_res = client.get(f"/api/v1/documents/{pdf_id}/pages")
    assert pages_res.status_code == 200
    assert pages_res.json()["page_count"] == 8
    assert 7 in pages_res.json()["scanned_pages"]

    conf_id: str | None = None
    try:
        c_res = client.post(
            "/api/v1/conferences",
            json={
                "name": f"StageHConf {slug}",
                "acronym": f"SH{slug[:4]}",
                "official_url": f"https://stageh-{slug}.example.org/",
                "year": 2027,
                "edition_label": "2027",
                "location": "Virtual",
            },
        )
        assert c_res.status_code == 201
        conf_id = c_res.json()["id"]
        ed_id = c_res.json()["editions"][0]["id"]

        conf_html = """
        <html><head><title>StageH Conf 2027</title></head><body>
          <p>Abstract must be at most 10 words.</p>
          <p>Submit manuscripts in DOCX or PDF format.</p>
        </body></html>
        """
        with get_session_factory()() as db:
            with httpx.Client(
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(200, headers={"Content-Type": "text/html"}, text=conf_html)
                )
            ) as mock_http:
                run_edition_extraction(
                    db,
                    uuid.UUID(conf_id),
                    uuid.UUID(ed_id),
                    resolver=lambda _h, _p: ["93.184.216.34"],
                    custom_client=mock_http,
                )

        an_docx = client.post(f"/api/v1/documents/{docx_id}/analyze")
        assert an_docx.status_code == 201
        an_pdf = client.post(f"/api/v1/documents/{pdf_id}/analyze")
        assert an_pdf.status_code == 201

        comp_docx = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": docx_id, "conference_id": conf_id, "edition_id": ed_id},
        )
        assert comp_docx.status_code == 201

        comp_pdf = client.post(
            "/api/v1/compliance/assessments",
            json={"document_id": pdf_id, "conference_id": conf_id, "edition_id": ed_id},
        )
        assert comp_pdf.status_code == 201

        # DOCX artifact validation
        gen_docx = client.post(
            f"/api/v1/documents/{docx_id}/annotations/generate",
            json={
                "analysis_id": an_docx.json()["id"],
                "assessment_id": comp_docx.json()["id"],
            },
        )
        assert gen_docx.status_code == 201
        docx_art = gen_docx.json()
        assert docx_art["applied_count"] >= 2

        dl_docx = client.get(f"/api/v1/documents/{docx_id}/artifacts/{docx_art['id']}/download")
        assert dl_docx.status_code == 200
        reopened_docx = Document(io.BytesIO(dl_docx.content))
        hl_count = sum(
            len(p._element.findall(f".//{qn('w:highlight')}")) for p in reopened_docx.paragraphs
        )
        assert hl_count >= 2
        with zipfile.ZipFile(io.BytesIO(dl_docx.content), "r") as zf:
            assert "word/comments.xml" in zf.namelist()
            cxml = zf.read("word/comments.xml").decode("utf-8")
            assert "xref-missing-targets" in cxml
            assert "cite-unmatched-in-text" in cxml

        # PDF artifact validation + regeneration
        t1 = time.perf_counter()
        gen_pdf = client.post(
            f"/api/v1/documents/{pdf_id}/annotations/generate",
            json={
                "analysis_id": an_pdf.json()["id"],
                "assessment_id": comp_pdf.json()["id"],
            },
        )
        assert gen_pdf.status_code == 201
        pdf_gen_sec = time.perf_counter() - t1
        assert pdf_gen_sec >= 0.0
        pdf_art = gen_pdf.json()
        assert pdf_art["applied_count"] >= 2

        dl_pdf = client.get(f"/api/v1/documents/{pdf_id}/artifacts/{pdf_art['id']}/download")
        assert dl_pdf.status_code == 200
        reopened_pdf = pymupdf.open(stream=dl_pdf.content, filetype="pdf")
        try:
            assert reopened_pdf.page_count == 8
            p2_loaded = reopened_pdf.load_page(1)
            p2_annots = list(p2_loaded.annots() or [])
            assert len(p2_annots) >= 2
            assert any(a.type and a.type[0] == 8 for a in p2_annots)
            p7_loaded = reopened_pdf.load_page(6)
            assert len(list(p7_loaded.annots() or [])) == 0  # Scanned page untouched
        finally:
            reopened_pdf.close()

        # Verify original /file stream matches original SHA-256
        orig_stream = client.get(f"/api/v1/documents/{pdf_id}/file")
        assert orig_stream.status_code == 200
        assert hashlib.sha256(orig_stream.content).hexdigest() == pdf_hash

        # Cross-document isolation
        assert (
            client.get(f"/api/v1/documents/{docx_id}/artifacts/{pdf_art['id']}/download").status_code
            == 404
        )
        assert (
            client.get(f"/api/v1/documents/{docx_id}/artifacts/{pdf_art['id']}/summary").status_code
            == 404
        )

        # Original files on disk byte-for-byte unchanged
        storage = StorageService()
        assert hashlib.sha256(storage.read_original_bytes(f"{docx_id}.docx") or b"").hexdigest() == docx_hash
        assert hashlib.sha256(storage.read_original_bytes(f"{pdf_id}.pdf") or b"").hexdigest() == pdf_hash
    finally:
        client.delete(f"/api/v1/documents/{docx_id}")
        client.delete(f"/api/v1/documents/{pdf_id}")
        if conf_id is not None:
            client.delete(f"/api/v1/conferences/{conf_id}")
