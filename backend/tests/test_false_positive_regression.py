from app.modules.citations import analyze_citations_and_references
from app.modules.figures_tables import analyze_figures_tables_and_crossrefs
from app.modules.structure import analyze_structure_and_sections


def test_hierarchy_aware_structure_eliminates_subsection_false_positives():
    paragraphs = [
        {"index": 0, "style": "Abstract", "is_heading": False, "text": "Abstract— This paper presents a smart platform for client-developer matching."},
        {"index": 1, "style": "Abstract", "is_heading": False, "text": "The accuracy and F1-score were both 0.94 across evaluation splits."},
        {"index": 2, "style": "Heading 1", "is_heading": True, "heading_level": 1, "text": "Introduction"},
        {"index": 3, "style": "Normal", "is_heading": False, "text": "Software teams face rapid matching challenges in distributed environments today."},
        {"index": 4, "style": "Heading 1", "is_heading": True, "heading_level": 1, "text": "LITERATURE REVIEW"},
        {"index": 5, "style": "Normal", "is_heading": False, "text": "Prior studies examined recommender systems and skill matching across software repositories."},
        {"index": 6, "style": "Heading 1", "is_heading": True, "heading_level": 1, "text": "METHODOLOGY"},
        {"index": 7, "style": "Heading 2", "is_heading": True, "heading_level": 2, "text": "System Overview"},
        {"index": 8, "style": "Normal", "is_heading": False, "text": "The system integrates client and developer modules using TF-IDF and clustering."},
        {"index": 9, "style": "Normal", "is_heading": False, "text": "1. Keyword-based matching"},
        {"index": 10, "style": "Normal", "is_heading": False, "text": "2. Semantic similarity scoring"},
        {"index": 11, "style": "Heading 1", "is_heading": True, "heading_level": 1, "text": "RESULTS AND DISCUSSION"},
        {"index": 12, "style": "Normal", "is_heading": False, "text": "A . Experimental Setup :"},
        {"index": 13, "style": "Normal", "is_heading": False, "text": "Experiments were conducted on a curated dataset of 500 developer profiles."},
        {"index": 14, "style": "Normal", "is_heading": False, "text": "B . Requirement - Developer Matching Results :"},
        {"index": 15, "style": "Normal", "is_heading": False, "text": "Matching precision reached 94 percent across benchmark queries."},
        {"index": 16, "style": "Normal", "is_heading": False, "text": "C . Team Structuring Results"},
        {"index": 17, "style": "Normal", "is_heading": False, "text": "K-means clustering formed balanced multi-skill teams consistently."},
        {"index": 18, "style": "Normal", "is_heading": False, "text": "D . Credibility Prediction Results"},
        {"index": 19, "style": "Normal", "is_heading": False, "text": "Logistic regression achieved strong calibration on developer credibility."},
        {"index": 20, "style": "Heading 2", "is_heading": True, "heading_level": 2, "text": "H . Key Findings"},
        {"index": 21, "style": "Normal", "is_heading": False, "text": "Combining semantic matching with clustering improves team quality."},
        {"index": 22, "style": "Heading 1", "is_heading": True, "heading_level": 1, "text": "CONCLUSION"},
        {"index": 23, "style": "Normal", "is_heading": False, "text": "We demonstrated an end-to-end platform for client-developer matching and team formation."},
        {"index": 24, "style": "Heading 1", "is_heading": True, "heading_level": 1, "text": "REFERENCES"},
        {"index": 25, "style": "Normal", "is_heading": False, "text": "[1] L. Zhang and Y. Zhou, “Machine Learning for Resource Allocation,” IEEE Access, 2024."},
    ]
    extracted = {"paragraphs": paragraphs, "tables": [], "ordered_blocks": []}
    st, sc, findings = analyze_structure_and_sections(extracted)

    assert st["expected_sections_status"]["abstract"] == "detected"
    assert st["expected_sections_status"]["introduction"] == "detected"
    assert st["expected_sections_status"]["methodology"] == "detected"
    assert st["expected_sections_status"]["results"] == "detected"
    assert st["expected_sections_status"]["discussion"] == "detected"
    assert st["expected_sections_status"]["conclusion"] == "detected"
    assert st["expected_sections_status"]["references"] == "detected"
    assert st["duplicate_sections"] == []
    assert st["order_anomalies"] == []

    finding_ids = {f["finding_id"] for f in findings}
    assert "struct-core-sections-present" in finding_ids
    assert "sec-empty-sections" not in finding_ids
    assert not any(fid.startswith("struct-duplicate-") for fid in finding_ids)
    assert not any(fid.startswith("struct-order-") for fid in finding_ids)


def test_hierarchical_and_ieee_figure_table_captions_no_false_duplicates():
    paragraphs = [
        {"index": 0, "text": "As shown in Fig. 1.1 and Fig. 1.2, and summarized in Table I, the pipeline performs well."},
        {"index": 1, "text": "Figure 1.1: Client Requirement Processing"},
        {"index": 2, "text": "Figure 1.2: Developer Skill Matching"},
        {"index": 3, "text": "TABLE I. Summary of Evaluation Metrics"},
    ]
    extracted = {
        "paragraphs": paragraphs,
        "tables": [{"index": 0, "num_rows": 2, "num_cols": 2, "cells": [{"text": "Metric"}, {"text": "Score"}]}],
        "ordered_blocks": [],
        "structure": {"embedded_image_count": 2},
        "warnings": [],
    }
    ft, xr, findings = analyze_figures_tables_and_crossrefs(extracted)
    assert [c["number"] for c in ft["figure_captions"]] == ["1.1", "1.2"]
    assert [c["number"] for c in ft["table_captions"]] == ["I"]
    assert ft["duplicate_figure_numbers"] == []
    assert ft["duplicate_table_numbers"] == []
    assert not any(f["finding_id"] == "fig-duplicate-numbering" for f in findings)
    assert any(f["finding_id"] == "xref-all-matched" for f in findings)


def test_ieee_quoted_title_references_not_falsely_flagged_incomplete():
    paragraphs = [
        {"index": 0, "is_heading": True, "heading_level": 1, "text": "Introduction"},
        {"index": 1, "is_heading": False, "text": "Prior work [1] and [2] studied recommendation."},
        {"index": 2, "is_heading": True, "heading_level": 1, "text": "REFERENCES"},
        {"index": 3, "is_heading": False, "text": "L. Zhang and Y. Zhou, “Machine Learning for Intelligent Resource Allocation Systems,” IEEE Access, 2024."},
        {"index": 4, "is_heading": False, "text": "Incomplete Entry."},
    ]
    extracted = {"paragraphs": paragraphs}
    ct, rf, findings = analyze_citations_and_references(extracted, verify_external=False)
    assert rf["total_references"] == 2
    assert rf["references"][0]["is_incomplete"] is False
    assert rf["references"][0]["title"] == "Machine Learning for Intelligent Resource Allocation Systems"
    assert rf["references"][0]["year"] == "2024"
    assert rf["references"][1]["is_incomplete"] is True
    assert rf["incomplete_references_count"] == 1


def test_figure_number_boundary_and_references_section_exclusion():
    paragraphs = [
        {"index": 0, "is_heading": True, "heading_level": 1, "text": "Introduction"},
        {"index": 1, "is_heading": False, "text": "As shown in Figure 1.10, accuracy improves over baseline."},
        {"index": 2, "is_heading": False, "text": "Figure 1.1: Baseline Architecture"},
        {"index": 3, "is_heading": False, "text": "Figure 1.10: Improved Architecture"},
        {"index": 4, "is_heading": True, "heading_level": 1, "text": "REFERENCES"},
        {"index": 5, "is_heading": False, "text": "[1] A. Author, Figure 1.1: Quoted title in references, IEEE, 2024."},
    ]
    extracted = {
        "paragraphs": paragraphs,
        "tables": [],
        "ordered_blocks": [],
        "structure": {"embedded_image_count": 2},
        "warnings": [],
    }
    ft, xr, findings = analyze_figures_tables_and_crossrefs(extracted)
    assert xr["unreferenced_figures"] == ["1.1"]
    assert not any(r["paragraph_index"] == 5 for r in xr["references"])
    assert any(f["finding_id"] == "xref-unreferenced-figures" for f in findings)


def test_split_word_runs_merged_for_figure_caption_and_callout(tmp_path):
    from docx import Document
    from app.modules.document.extractor import extract_docx_content

    doc = Document()
    p_call = doc.add_paragraph()
    p_call.add_run("See Fig")
    p_call.add_run(". 2.1 ")
    p_call.add_run("for details.")

    p_cap = doc.add_paragraph()
    p_cap.add_run("Figure ")
    p_cap.add_run("2.")
    p_cap.add_run("1: Split Run Caption")

    sample = tmp_path / "split_runs.docx"
    doc.save(sample)
    raw_bytes = sample.read_bytes()
    extracted = extract_docx_content(
        raw_bytes=raw_bytes,
        original_filename="split_runs.docx",
        file_size=len(raw_bytes),
    ).content
    ft, xr, _ = analyze_figures_tables_and_crossrefs(extracted)
    assert [c["number"] for c in ft["figure_captions"]] == ["2.1"]
    assert xr["unreferenced_figures"] == []


def test_anchor_service_anchors_all_seven_unreferenced_figures():
    from app.services.anchor_service import _extract_all_finding_excerpts

    finding = {
        "finding_id": "xref-unreferenced-figures",
        "evidence": [f"Figure 1.{i}: Caption {i}" for i in range(1, 8)],
    }
    excerpts = _extract_all_finding_excerpts(finding)
    assert len(excerpts) == 7


def test_ieee_default_margins_deviation_is_warning_not_issue():
    from types import SimpleNamespace
    from app.modules.conference.standard_selector import select_formatting_standard
    from app.modules.formatting.analyzer import evaluate_formatting_against_standard

    decision = select_formatting_standard(
        latest_run=SimpleNamespace(status="COMPLETED"),
        requirements=[
            SimpleNamespace(
                category="deadline",
                requirement_key="paper_submission_deadline",
                verification_status="VERIFIED",
                normalized_value={"date": "2028-05-01"},
                evidence_items=[],
            )
        ],
    )
    assert decision.selection_mode == "IEEE_DEFAULT"
    findings = evaluate_formatting_against_standard(
        {
            "formatting_profile": {
                "page_size": "A4",
                "width_in": 8.27,
                "height_in": 11.69,
                "margins_verifiable": True,
                "margins_in": {"top_in": 0.38, "bottom_in": 1.0, "left_in": 0.62, "right_in": 0.62},
                "column_layout": "single-column",
                "column_count": 1,
                "dominant_font_family": "Bookman Old Style",
                "dominant_font_size_pt": 10.0,
                "line_spacing_verifiable": False,
            },
            "has_keywords": True,
            "detected_citation_style": "numeric",
        },
        decision,
    )
    by_rule = {f["rule_id"]: f for f in findings}
    assert by_rule["FMT_PAGE_MARGINS"]["status"] == "WARNING"
    assert by_rule["FMT_PAGE_SIZE"]["status"] == "WARNING"
    assert by_rule["FMT_FONT_SIZE"]["status"] == "PASS"
    assert by_rule["FMT_LINE_SPACING"]["status"] == "UNKNOWN"


def test_mocked_provider_failure_returns_unavailable_never_not_found():
    import httpx
    from app.modules.citations.reference_verifier import clear_verification_cache, verify_all_references

    clear_verification_cache()
    transport = httpx.MockTransport(lambda req: httpx.Response(503, json={"error": "unavailable"}))
    with httpx.Client(transport=transport) as client:
        results, summary = verify_all_references(
            [{"ref_id": "ref-1", "raw_text": "A. Author, Sample Title, IEEE, 2024.", "title": "Sample Title", "authors": "A. Author", "year": "2024"}],
            client=client,
            use_cache=False,
        )
    assert results[0]["verification_status"] == "VERIFICATION_UNAVAILABLE"
    assert summary["VERIFICATION_UNAVAILABLE"] == 1
    assert summary["NOT_FOUND"] == 0
    assert all("query" in pc and "timestamp" in pc for pc in results[0]["providers_checked"])


def test_readiness_summary_reconciles_primary_and_advisory_warnings():
    from app.modules.compliance.readiness import evaluate_readiness

    findings = [
        {"status": "PASS", "category": "conference_requirement", "requirement_key": "accepted_file_formats"},
        {"status": "PASS", "category": "formatting_baseline", "requirement_key": "font_size", "comparison_details": {"selection_mode": "IEEE_DEFAULT"}},
        {"status": "WARNING", "category": "conference_requirement", "requirement_key": "review_anonymity_policy"},
        {"status": "WARNING", "category": "intrinsic_manuscript_quality", "requirement_key": "unreferenced_figures"},
        {"status": "WARNING", "category": "formatting_baseline", "requirement_key": "paper_size", "comparison_details": {"selection_mode": "IEEE_DEFAULT"}},
        {"status": "WARNING", "category": "formatting_baseline", "requirement_key": "page_margins", "comparison_details": {"selection_mode": "IEEE_DEFAULT"}},
        {"status": "UNKNOWN", "category": "conference_requirement", "requirement_key": "page_limit"},
        {"status": "NOT_APPLICABLE", "category": "deadline", "requirement_key": "submission_deadline"},
    ]
    res = evaluate_readiness(findings)
    assert res["warning_count"] == 2
    bd = res["breakdown"]
    assert bd["conference_warnings"] == 1
    assert bd["intrinsic_warnings"] == 1
    assert bd["advisory_warnings"] == 2
    assert bd["advisory_passes"] == 1
    assert bd["primary_passes"] == 1
    assert bd["total_detailed_warnings"] == 4


def test_reference_verification_status_specific_findings_no_verified_highlight():
    from types import SimpleNamespace
    import uuid
    from unittest.mock import MagicMock, patch
    from app.services import analysis_service

    doc_id = uuid.uuid4()
    ana_id = uuid.uuid4()
    refs = [
        {"ref_id": "ref-1", "raw_text": "[1] Verified Paper, 2024.", "title": "Verified Paper", "authors": "A. One", "year": "2024"},
        {"ref_id": "ref-2", "raw_text": "[2] Partial Paper, 2023.", "title": "Partial Paper", "authors": "B. Two", "year": "2023"},
        {"ref_id": "ref-3", "raw_text": "[3] Missing Paper, 2022.", "title": "Missing Paper", "authors": "C. Three", "year": "2022"},
        {"ref_id": "ref-4", "raw_text": "[4] Mismatch Paper, 2021.", "title": "Mismatch Paper", "authors": "D. Four", "year": "2021"},
        {"ref_id": "ref-5", "raw_text": "[5] Conflict Paper, 2020.", "title": "Conflict Paper", "authors": "E. Five", "year": "2020"},
        {"ref_id": "ref-6", "raw_text": "[6] Offline Paper, 2019.", "title": "Offline Paper", "authors": "F. Six", "year": "2019"},
    ]
    mock_analysis = SimpleNamespace(
        id=ana_id,
        document_id=doc_id,
        references_result={"references": refs},
        findings=[{"finding_id": "ref-not-found-ref-1", "module_name": "citations"}],
    )
    mock_db = MagicMock()
    mock_db.execute.return_value.scalars.return_value = []

    fake_results = [
        {"ref_id": "ref-1", "verification_status": "VERIFIED", "explanation": "Verified", "matched_record": {"title": "Verified Paper"}, "identity_evidence": {}, "mismatched_fields": [], "source_provider": "Crossref", "source_url": "https://doi.org/10.1/1", "doi_resolves": True, "is_cached": False, "verified_at": "2026-12-29T00:00:00Z", "providers_checked": []},
        {"ref_id": "ref-2", "verification_status": "PARTIALLY_VERIFIED", "explanation": "Partial", "matched_record": {"title": "Partial Paper"}, "identity_evidence": {"author_comparison": {"provider_authors_missing": True}}, "mismatched_fields": [], "source_provider": "OpenAlex", "source_url": "https://openalex.org/W1", "doi_resolves": None, "is_cached": False, "verified_at": "2026-12-29T00:00:00Z", "providers_checked": []},
        {"ref_id": "ref-3", "verification_status": "NOT_FOUND", "explanation": "Not found in databases.", "matched_record": None, "identity_evidence": {}, "mismatched_fields": [], "source_provider": None, "source_url": None, "doi_resolves": None, "is_cached": False, "verified_at": "2026-12-29T00:00:00Z", "providers_checked": []},
        {"ref_id": "ref-4", "verification_status": "METADATA_MISMATCH", "explanation": "Year differs", "matched_record": {"title": "Mismatch Paper"}, "identity_evidence": {}, "mismatched_fields": [{"field": "year", "cited": "2021", "published": "2020"}], "source_provider": "Crossref", "source_url": "https://doi.org/10.1/4", "doi_resolves": True, "is_cached": False, "verified_at": "2026-12-29T00:00:00Z", "providers_checked": []},
        {"ref_id": "ref-5", "verification_status": "CONFLICTING_RECORDS", "explanation": "Conflicting", "matched_record": {"title": "Conflict Paper"}, "identity_evidence": {}, "mismatched_fields": [], "source_provider": "Crossref", "source_url": None, "doi_resolves": None, "is_cached": False, "verified_at": "2026-12-29T00:00:00Z", "providers_checked": []},
        {"ref_id": "ref-6", "verification_status": "VERIFICATION_UNAVAILABLE", "explanation": "503 unavailable", "matched_record": None, "identity_evidence": {}, "mismatched_fields": [], "source_provider": None, "source_url": None, "doi_resolves": None, "is_cached": False, "verified_at": "2026-12-29T00:00:00Z", "providers_checked": []},
    ]
    fake_summary = {"total_references": 6, "VERIFIED": 1, "PARTIALLY_VERIFIED": 1, "NOT_FOUND": 1, "METADATA_MISMATCH": 1, "CONFLICTING_RECORDS": 1, "VERIFICATION_UNAVAILABLE": 1}

    with (
        patch.object(analysis_service, "get_latest_analysis_for_document", return_value=mock_analysis),
        patch.object(analysis_service, "verify_all_references", return_value=(fake_results, fake_summary)),
        patch.object(analysis_service, "_persist_reference_verifications", return_value=[]),
        patch.object(analysis_service, "get_document_by_id", return_value=SimpleNamespace(id=doc_id)),
        patch.object(analysis_service, "anchor_phase3_findings", return_value=[]),
    ):
        analysis_service.verify_document_references(mock_db, doc_id, use_cache=False)

    fids = {f["finding_id"]: f for f in mock_analysis.findings}
    assert "ref-not-found-ref-1" not in fids
    assert not any(k.endswith("-ref-1") for k in fids)
    assert fids["ref-partially-verified-ref-2"]["status"] == "WARNING"
    assert fids["ref-not-found-ref-3"]["status"] == "WARNING"
    assert "fabricated" not in fids["ref-not-found-ref-3"]["detailed_explanation"].lower()
    assert fids["ref-metadata-mismatch-ref-4"]["status"] == "ISSUE"
    assert fids["ref-conflicting-ref-5"]["status"] == "WARNING"
    assert fids["ref-unavailable-ref-6"]["status"] == "UNKNOWN"


def test_double_blind_anonymization_inspects_headers_and_visible_cues(tmp_path):
    from docx import Document
    from app.modules.compliance.normalizer import NormalizedRequirement
    from app.modules.compliance.rules import evaluate_normalized_requirement
    from app.modules.document.extractor import extract_docx_content

    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "Author Draft Header"
    doc.add_paragraph("Paper Title")
    doc.add_paragraph("Department of Computer Science, Example University, author@example.edu")
    doc.add_paragraph("Abstract")
    doc.add_paragraph("This paper evaluates a system.")
    sample = tmp_path / "anon_check.docx"
    doc.save(sample)
    raw = sample.read_bytes()
    ext = extract_docx_content(raw_bytes=raw, original_filename="anon_check.docx", file_size=len(raw))
    signals = ext.content["anonymization_signals"]
    assert "Author Draft Header" in signals["header_footer_texts"]
    assert len(signals["visible_author_cues"]) == 1

    norm_req = NormalizedRequirement(
        conference_requirement_id=None,
        category="submission",
        requirement_key="review_anonymity_policy",
        raw_text="Double-blind review",
        expected_value={"policy": "double-blind"},
        comparison_operator=None,
        unit=None,
        conditions=None,
        verification_status="VERIFIED",
        evaluable=True,
        unsupported_reason=None,
        evidence_refs=[],
    )
    res = evaluate_normalized_requirement(
        norm_req,
        {
            "document_id": "d1",
            "document_analysis_id": "a1",
            "metadata_author": None,
            "metadata_last_modified_by": None,
            "anonymization_signals": signals,
        },
    )
    assert res["status"] == "WARNING"
    assert "visible_email_or_affiliation" in res["actual_value"]["exposed_metadata_fields"]
