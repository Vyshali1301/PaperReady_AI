from datetime import datetime, timezone
import hashlib
import io
from types import SimpleNamespace

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
import httpx
import pytest

from app.core.config import settings
from app.modules.annotations.docx_annotator import AnnotationInput, generate_annotated_docx
from app.modules.citations.reference_verifier import (
    clear_verification_cache,
    verify_all_references,
)
from app.modules.compliance.engine import run_compliance_evaluation
from app.modules.conference.html_parser import parse_conference_html
from app.modules.conference.standard_selector import (
    IEEE_DEFAULT_NOTICE,
    IEEE_PROVISIONAL_NOTICE,
    select_formatting_standard,
)
from app.modules.conference.template_inspector import inspect_docx_template_bytes
from app.modules.document.extractor import extract_docx_content


def _build_docx_bytes(
    *,
    width_in: float = 8.5,
    height_in: float = 11.0,
    margin_in: float = 1.0,
    columns: int = 1,
    font_name: str = "Arial",
    font_size_pt: float = 12.0,
    paragraphs: list[str] | None = None,
) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(width_in)
    sec.page_height = Inches(height_in)
    sec.top_margin = Inches(margin_in)
    sec.bottom_margin = Inches(margin_in)
    sec.left_margin = Inches(margin_in)
    sec.right_margin = Inches(margin_in)
    if columns >= 2:
        cols = sec._sectPr.find(qn("w:cols"))
        if cols is None:
            cols = OxmlElement("w:cols")
            sec._sectPr.append(cols)
        cols.set(qn("w:num"), str(columns))

    normal = doc.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(font_size_pt)

    for text in paragraphs or ["Sample Research Paper", "Abstract", "This is a test abstract."]:
        p = doc.add_paragraph(text)
        for r in p.runs:
            r.font.name = font_name
            r.font.size = Pt(font_size_pt)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_conference_standard_selection_rules_a_b_c():
    # Rule A: ACM explicit overrides IEEE
    acm_req = SimpleNamespace(
        category="formatting",
        requirement_key="template_or_style",
        verification_status="VERIFIED",
        normalized_value={"templates": ["ACM"]},
        evidence_items=[],
    )
    dec_acm = select_formatting_standard(latest_run=SimpleNamespace(status="COMPLETED"), requirements=[acm_req])
    assert dec_acm.standard_code == "ACM"
    assert dec_acm.selection_mode == "CONFERENCE_EXPLICIT"
    assert dec_acm.is_provisional is False

    # Rule B: Verified guidelines, no format specified -> IEEE Default
    deadline_req = SimpleNamespace(
        category="deadline",
        requirement_key="paper_submission_deadline",
        verification_status="VERIFIED",
        normalized_value={"date": "2028-05-01"},
        evidence_items=[],
    )
    dec_default = select_formatting_standard(latest_run=SimpleNamespace(status="COMPLETED"), requirements=[deadline_req])
    assert dec_default.standard_code == "IEEE"
    assert dec_default.selection_mode == "IEEE_DEFAULT"
    assert dec_default.reason_message == IEEE_DEFAULT_NOTICE
    assert dec_default.is_provisional is False

    # Rule C: Failed/unverified extraction -> IEEE Provisional
    dec_prov = select_formatting_standard(latest_run=SimpleNamespace(status="FAILED"), requirements=[])
    assert dec_prov.standard_code == "IEEE"
    assert dec_prov.selection_mode == "IEEE_PROVISIONAL"
    assert dec_prov.reason_message == IEEE_PROVISIONAL_NOTICE
    assert dec_prov.is_provisional is True


def test_template_inspector_and_html_template_link_discovery():
    html = """
    <html><head><title>Conf 2026</title></head><body>
      <p>Use the official <a href="/files/conf-template.docx">Official Author Template</a>.</p>
      <p>Single-spaced, 1-inch margins, IEEE citation style, 3-5 keywords required.</p>
    </body></html>
    """
    parsed = parse_conference_html(url="https://example-conf.org/cfp", html=html)
    assert any(u == "https://example-conf.org/files/conf-template.docx" for u, _ in parsed.template_links)

    tmpl_bytes = _build_docx_bytes(width_in=8.27, height_in=11.69, margin_in=0.75, columns=2, font_name="Times New Roman", font_size_pt=10.0)
    cands, lims = inspect_docx_template_bytes(
        tmpl_bytes,
        source_url="https://example-conf.org/files/conf-template.docx",
        source_title="Official Author Template",
        retrieved_at=datetime.now(timezone.utc),
    )
    assert not lims
    keys = {c["requirement_key"]: c["normalized_value"] for c in cands}
    assert keys["paper_size"]["paper_size"] == "A4"
    assert keys["column_layout"]["column_layout"] == "double-column"
    assert keys["font_family"]["font_family"] == "Times New Roman"
    assert keys["font_size"]["font_size"] == 10.0


def test_formatting_compliance_ieee_default_and_honest_unknowns():
    raw_docx = _build_docx_bytes(
        width_in=8.27,
        height_in=11.69,  # A4 instead of IEEE US Letter
        margin_in=1.25,
        columns=1,  # single-column instead of IEEE double-column
        font_name="Arial",
        font_size_pt=12.0,
    )
    ext = extract_docx_content(raw_bytes=raw_docx, original_filename="paper.docx", file_size=len(raw_docx))
    doc = SimpleNamespace(
        id="doc-1",
        original_filename="paper.docx",
        file_extension=".docx",
        file_size=len(raw_docx),
        document_metadata=ext.metadata,
        extracted_content=ext.content,
    )
    analysis = SimpleNamespace(
        id="ana-1",
        section_result={"section_analyses": []},
        structure_result={"expected_sections_status": {}},
        cross_reference_result={"summary": {}},
        citations_result={"detected_style": "numeric", "unmatched_citations_count": 0},
        references_result={"unused_references_count": 0},
        findings=[],
    )
    # Conference specifies page_limit (unverifiable in DOCX -> UNKNOWN) and no template -> IEEE Default checks run
    page_req = SimpleNamespace(
        id="req-page",
        category="formatting",
        requirement_key="max_page_count",
        raw_text="Maximum 6 pages",
        normalized_value={"max_pages": 6},
        value_fingerprint="fp-1",
        unit="pages",
        conditions=None,
        verification_status="VERIFIED",
        evidence_items=[],
    )
    res = run_compliance_evaluation(
        document=doc,
        document_analysis=analysis,
        conference_requirements=[page_req],
        latest_extraction_run=SimpleNamespace(status="COMPLETED"),
    )
    by_rule = {f["rule_id"]: f for f in res["findings"]}
    assert by_rule["RULE_PAGE_LIMIT"]["status"] == "UNKNOWN"  # DOCX page count not fabricated
    assert by_rule["FMT_PAGE_SIZE"]["status"] == "WARNING"
    assert by_rule["FMT_COLUMN_LAYOUT"]["status"] == "WARNING"
    assert by_rule["FMT_FONT_SIZE"]["status"] == "WARNING"


def test_reference_verifier_all_statuses_and_no_fabricated_claim(monkeypatch):
    clear_verification_cache()
    monkeypatch.setattr(settings, "CROSSREF_ENABLED", True)
    monkeypatch.setattr(settings, "OPENALEX_ENABLED", True)
    monkeypatch.setattr(settings, "SEMANTIC_SCHOLAR_ENABLED", False)
    monkeypatch.setattr(settings, "DOI_RESOLVER_ENABLED", True)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/10.1000/ok" in url:
            return httpx.Response(200, json={"message": {"title": ["Deep Learning for Paper Review"], "author": [{"family": "Smith", "given": "Jane"}], "issued": {"date-parts": [[2023]]}, "DOI": "10.1000/ok"}})
        if "api.openalex.org/works/https://doi.org/10.1000/ok" in url:
            return httpx.Response(200, json={"id": "https://openalex.org/W1", "title": "Deep Learning for Paper Review", "publication_year": 2023, "doi": "https://doi.org/10.1000/ok", "authorships": [{"author": {"display_name": "Jane Smith"}}]})
        if "api.crossref.org/works/10.1000/mismatch" in url:
            return httpx.Response(200, json={"message": {"title": ["Graph Neural Networks"], "author": [{"family": "Doe", "given": "John"}], "issued": {"date-parts": [[2019]]}, "DOI": "10.1000/mismatch"}})
        if "api.crossref.org/works/10.1000/conflict" in url:
            return httpx.Response(200, json={"message": {"title": ["Conflict Paper Title"], "author": [{"family": "Lee"}], "issued": {"date-parts": [[2015]]}, "DOI": "10.1000/conflict"}})
        if "api.openalex.org/works/https://doi.org/10.1000/conflict" in url:
            return httpx.Response(200, json={"id": "https://openalex.org/W2", "title": "Conflict Paper Title", "publication_year": 2024, "doi": "https://doi.org/10.1000/conflict", "authorships": [{"author": {"display_name": "Lee"}}]})
        if "doi.org/api/handles/" in url:
            return httpx.Response(200, json={"responseCode": 1})
        return httpx.Response(404, json={})

    refs = [
        {"ref_id": "ref-1", "raw_text": "Smith, J. (2023). Deep Learning for Paper Review. doi:10.1000/ok", "title": "Deep Learning for Paper Review", "authors": "Smith, J.", "year": "2023", "doi": "10.1000/ok"},
        {"ref_id": "ref-2", "raw_text": "Doe, J. (2024). Graph Neural Networks. doi:10.1000/mismatch", "title": "Graph Neural Networks", "authors": "Doe, J.", "year": "2024", "doi": "10.1000/mismatch"},
        {"ref_id": "ref-3", "raw_text": "Lee (2015). Conflict Paper Title. doi:10.1000/conflict", "title": "Conflict Paper Title", "authors": "Lee", "year": "2015", "doi": "10.1000/conflict"},
        {"ref_id": "ref-4", "raw_text": "Kumar, R. (2025). Regional Workshop Unindexed Study.", "title": "Regional Workshop Unindexed Study", "authors": "Kumar, R.", "year": "2025", "doi": None},
    ]

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        results, summary = verify_all_references(refs, client=client, use_cache=True)

    assert summary["total_references"] == 4
    assert results[0]["verification_status"] == "VERIFIED"
    assert results[1]["verification_status"] == "METADATA_MISMATCH"
    assert any(m["field"] == "year" for m in results[1]["mismatched_fields"])
    assert results[2]["verification_status"] == "CONFLICTING_RECORDS"
    assert results[3]["verification_status"] == "NOT_FOUND"
    assert "fabricated" not in results[3]["explanation"].lower()

    # Second call uses cache
    with httpx.Client(transport=transport) as client:
        cached_results, _ = verify_all_references([refs[0]], client=client, use_cache=True)
    assert cached_results[0]["is_cached"] is True

    # Unavailable when all providers fail
    clear_verification_cache()
    err_transport = httpx.MockTransport(lambda req: httpx.Response(503))
    with httpx.Client(transport=err_transport) as client:
        unavail, _ = verify_all_references([refs[0]], client=client, use_cache=False)
    assert unavail[0]["verification_status"] == "VERIFICATION_UNAVAILABLE"


def test_docx_annotation_preserves_original_and_annotates_reference_mismatch():
    ref_text = "[1] Doe, J. (2024). Graph Neural Networks. doi:10.1000/mismatch"
    raw_docx = _build_docx_bytes(paragraphs=["Title", "References", ref_text])
    orig_sha = hashlib.sha256(raw_docx).hexdigest()

    ann_input = AnnotationInput(
        anchor_id="anc-1",
        finding_id="ref-metadata-mismatch-ref-1",
        analysis_module="citations",
        title="Reference Metadata Mismatch",
        explanation="Cited year 2024 differs from published year 2019.",
        evidence=ref_text,
        suggested_action="Update year to 2019.",
        severity="high",
        finding_status="ISSUE",
        matching_method="exact",
        matching_confidence=1.0,
        paragraph_index=2,
        table_index=None,
        table_row_index=None,
        table_col_index=None,
        char_start=0,
        char_end=len(ref_text),
        exact_excerpt=ref_text,
    )
    res = generate_annotated_docx(raw_docx, [ann_input])
    assert hashlib.sha256(raw_docx).hexdigest() == orig_sha
    assert res.applied_count == 1
    assert res.file_hash != orig_sha


def test_reference_identity_gate_rejects_unrelated_topic_and_figure_hits(monkeypatch):
    clear_verification_cache()
    monkeypatch.setattr(settings, "CROSSREF_ENABLED", True)
    monkeypatch.setattr(settings, "OPENALEX_ENABLED", True)
    monkeypatch.setattr(settings, "SEMANTIC_SCHOLAR_ENABLED", False)
    monkeypatch.setattr(settings, "DOI_RESOLVER_ENABLED", False)

    def handler(request: httpx.Request) -> httpx.Response:
        q = str(request.url.params.get("query.bibliographic") or request.url.params.get("search") or "").lower()
        if "workforce allocation" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Comparing Collaborative Filtering and Hybrid based Approaches for Movie Recommendation"], "author": [{"family": "Rahman"}], "issued": {"date-parts": [[2020]]}}]}})
        if "precision-recall tradeoff" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Figure 10: Precision Recall curves for models."], "author": [{"family": "Lee"}], "issued": {"date-parts": [[2021]]}}]}})
        if "semantic embeddings" in q and "text-aware" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["A Hybrid Movie Recommendation System Using BERT-Based Semantic Embeddings and SVD Collaborative Filtering"], "author": [{"family": "Liu"}], "issued": {"date-parts": [[2021]]}}]}})
        if "abbreviated" in q or "smart resource" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Smart Resource Allocation: A Survey"], "author": [{"given": "Lei", "family": "Zhang"}, {"given": "Yu", "family": "Zhou"}], "issued": {"date-parts": [[2024]]}}]}})
        if "different authors" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Different Authors Similar Title Investigation"], "author": [{"family": "CompletelyDifferent"}], "issued": {"date-parts": [[2022]]}}]}})
        return httpx.Response(200, json={"message": {"items": []}})

    refs = [
        # Unrelated topic with shared keywords -> NOT_FOUND (not METADATA_MISMATCH)
        {"ref_id": "ref-6", "raw_text": "M. Rahman (2020). Hybrid Recommendation Approaches for Smart Workforce Allocation.", "title": "Hybrid Recommendation Approaches for Smart Workforce Allocation", "authors": "M. Rahman", "year": "2020", "doi": None},
        # Figure artifact hit -> NOT_FOUND
        {"ref_id": "ref-22", "raw_text": "J. Lee (2021). Precision-Recall Tradeoff in Workforce Prediction Models.", "title": "Precision-Recall Tradeoff in Workforce Prediction Models", "authors": "J. Lee", "year": "2021", "doi": None},
        # Unrelated movie recommender -> NOT_FOUND
        {"ref_id": "ref-8", "raw_text": "Y. Liu (2021). Text-Aware Recommendation Using Semantic Embeddings.", "title": "Text-Aware Recommendation Using Semantic Embeddings", "authors": "Y. Liu", "year": "2021", "doi": None},
        # Abbreviated author names + punctuation difference + missing DOI -> VERIFIED
        {"ref_id": "ref-abbr", "raw_text": "L. Zhang and Y. Zhou (2024). Smart Resource Allocation - A Survey.", "title": "Smart Resource Allocation - A Survey", "authors": "L. Zhang and Y. Zhou", "year": "2024", "doi": None},
        # Similar title but completely different authors without DOI -> NOT_FOUND
        {"ref_id": "ref-diff-auth", "raw_text": "A. Smith (2022). Different Authors Same Title Study.", "title": "Different Authors Same Title Study", "authors": "A. Smith", "year": "2022", "doi": None},
    ]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results, summary = verify_all_references(refs, client=client, use_cache=False)

    assert results[0]["verification_status"] == "NOT_FOUND"
    assert results[0]["mismatched_fields"] == []
    assert results[1]["verification_status"] == "NOT_FOUND"
    assert results[2]["verification_status"] == "NOT_FOUND"
    assert results[3]["verification_status"] == "VERIFIED"
    assert results[4]["verification_status"] == "NOT_FOUND"
    assert summary["VERIFIED"] == 1
    assert summary["NOT_FOUND"] == 4


def test_partially_verified_and_author_edge_cases(monkeypatch):
    clear_verification_cache()
    monkeypatch.setattr(settings, "CROSSREF_ENABLED", True)
    monkeypatch.setattr(settings, "OPENALEX_ENABLED", False)
    monkeypatch.setattr(settings, "SEMANTIC_SCHOLAR_ENABLED", False)
    monkeypatch.setattr(settings, "DOI_RESOLVER_ENABLED", False)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        q = str(request.url.params.get("query.bibliographic") or "").lower()
        if "/works/10.1000/punct" in url:
            return httpx.Response(200, json={"message": {"title": ["Exact Paper: With Punctuation!"], "author": [{"given": "Alice", "family": "Smith"}], "issued": {"date-parts": [[2023]]}, "DOI": "10.1000/punct"}})
        if "missing provider authors" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Missing Provider Authors Study"], "author": [], "issued": {"date-parts": [[2022]]}}]}})
        if "exact matching authors" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Exact Matching Authors Study"], "author": [{"given": "Bob", "family": "Lee"}], "issued": {"date-parts": [[2022]]}}]}})
        if "exact different authors" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Exact Different Authors Study"], "author": [{"given": "Jianjun", "family": "Ni"}], "issued": {"date-parts": [[2021]]}, "container-title": ["Applied Sciences"]}]}})
        if "near exact matching" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Near Exact Matching Study in Practice"], "author": [{"given": "Carl", "family": "Chen"}], "issued": {"date-parts": [[2021]]}}]}})
        if "incomplete cited authors" in q:
            return httpx.Response(200, json={"message": {"items": [{"title": ["Incomplete Cited Authors Paper"], "author": [{"given": "Dana", "family": "Patel"}], "issued": {"date-parts": [[2020]]}}]}})
        return httpx.Response(200, json={"message": {"items": []}})

    refs = [
        {"ref_id": "r-missing-prov", "raw_text": "A. Author (2022). Missing Provider Authors Study.", "title": "Missing Provider Authors Study", "authors": "A. Author", "year": "2022", "doi": None},
        {"ref_id": "r-exact-match", "raw_text": "B. Lee (2022). Exact Matching Authors Study.", "title": "Exact Matching Authors Study", "authors": "B. Lee", "year": "2022", "doi": None},
        {"ref_id": "r-exact-diff", "raw_text": "X. Wang (2021). Exact Different Authors Study. Applied Sciences.", "title": "Exact Different Authors Study", "authors": "X. Wang", "year": "2021", "doi": None, "venue": "Applied Sciences"},
        {"ref_id": "r-near-match", "raw_text": "C. Chen (2021). Near Exact Matching Study.", "title": "Near Exact Matching Study", "authors": "C. Chen", "year": "2021", "doi": None},
        {"ref_id": "r-doi-punct", "raw_text": "A. Smith (2023). Exact Paper - With Punctuation. doi:10.1000/punct", "title": "Exact Paper - With Punctuation", "authors": "A. Smith", "year": "2023", "doi": "10.1000/punct"},
        {"ref_id": "r-incomp-cited", "raw_text": "(2020). Incomplete Cited Authors Paper.", "title": "Incomplete Cited Authors Paper", "authors": None, "year": "2020", "doi": None},
    ]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results, _ = verify_all_references(refs, client=client, use_cache=False)

    assert results[0]["verification_status"] == "PARTIALLY_VERIFIED"
    assert results[1]["verification_status"] == "VERIFIED"
    assert results[2]["verification_status"] == "PARTIALLY_VERIFIED"
    assert results[3]["verification_status"] == "PARTIALLY_VERIFIED"
    assert results[4]["verification_status"] == "VERIFIED"
    assert results[5]["verification_status"] == "PARTIALLY_VERIFIED"


def test_slide_template_excluded_from_paper_format_and_venue_containment():
    from app.modules.conference.formatting_extractor import extract_formatting_from_page

    html = (
        "<html><head><title>RICE 2026</title></head><body>"
        "<p>Present your accepted paper on the official RICE 2026 slide template. "
        "It is a 16:9 PowerPoint file and follows IEEE conference practice.</p>"
        "</body></html>"
    )
    parsed = parse_conference_html(url="https://www.riceconference.in/2026/cfp.html", html=html)
    cands = extract_formatting_from_page(parsed, retrieved_at=datetime.now(timezone.utc))
    assert not any(c["requirement_key"] == "template_or_style" for c in cands)
    other_req = SimpleNamespace(
        category="submission",
        requirement_key="review_anonymity_policy",
        verification_status="VERIFIED",
        normalized_value={"policy": "double-blind"},
        evidence_items=[],
    )
    dec = select_formatting_standard(latest_run=SimpleNamespace(status="COMPLETED"), requirements=[other_req])
    assert dec.selection_mode == "IEEE_DEFAULT"



