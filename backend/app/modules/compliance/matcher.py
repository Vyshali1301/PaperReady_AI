from typing import Any


def extract_paper_properties(doc: Any, analysis: Any) -> dict[str, Any]:
    """
    Extract verified manuscript properties from Phase 2 ResearchDocument
    and Phase 3 DocumentAnalysis for deterministic compliance matching.
    """
    doc_meta = getattr(doc, "document_metadata", None) or {}
    extracted_content = getattr(doc, "extracted_content", None) or {}
    formatting_profile = extracted_content.get("formatting_profile") or {}
    paragraphs = extracted_content.get("paragraphs") or []
    section_result = getattr(analysis, "section_result", None) or {}
    structure_result = getattr(analysis, "structure_result", None) or {}
    cross_ref_result = getattr(analysis, "cross_reference_result", None) or {}
    citations_result = getattr(analysis, "citations_result", None) or {}
    references_result = getattr(analysis, "references_result", None) or {}
    findings = getattr(analysis, "findings", None) or []

    abstract_word_count: int | None = None
    abstract_heading: str | None = None
    for sec in section_result.get("section_analyses", []):
        if sec.get("canonical_type") == "abstract":
            abstract_word_count = sec.get("word_count")
            abstract_heading = sec.get("heading_text")
            break

    has_keywords = any(
        isinstance(p.get("text"), str)
        and any(kw in p["text"].lower()[:40] for kw in ("keywords", "index terms", "key words"))
        for p in paragraphs[:40]
    )
    total_word_count = sum(len((p.get("text") or "").split()) for p in paragraphs)

    file_ext = (getattr(doc, "file_extension", "") or "").strip().lower()
    if file_ext and not file_ext.startswith("."):
        file_ext = f".{file_ext}"

    return {
        "document_id": str(getattr(doc, "id")),
        "document_analysis_id": str(getattr(analysis, "id")),
        "original_filename": getattr(doc, "original_filename", None),
        "file_extension": file_ext,
        "file_size": getattr(doc, "file_size", None),
        "metadata_author": doc_meta.get("author"),
        "metadata_last_modified_by": doc_meta.get("last_modified_by"),
        "anonymization_signals": extracted_content.get("anonymization_signals") or {},
        "abstract_word_count": abstract_word_count,
        "abstract_heading": abstract_heading,
        "total_word_count": total_word_count,
        "has_keywords": has_keywords,
        "detected_citation_style": citations_result.get("detected_style"),
        "formatting_profile": formatting_profile,
        "expected_sections_status": structure_result.get("expected_sections_status", {}),
        "cross_ref_summary": cross_ref_result.get("summary", {}),
        "unreferenced_figures": cross_ref_result.get("unreferenced_figures", []),
        "unreferenced_tables": cross_ref_result.get("unreferenced_tables", []),
        "unmatched_citations_count": citations_result.get("unmatched_citations_count", 0),
        "unused_references_count": references_result.get("unused_references_count", 0),
        "analysis_findings": findings,
    }
