import uuid

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.analysis import (
    AnalysisStatusResponse,
    AnalyzeDocumentRequest,
    CitationsAnalysisResponse,
    CrossReferencesAnalysisResponse,
    DocumentAnalysisResponse,
    FiguresTablesAnalysisResponse,
    FindingSchema,
    SectionAnalysisResponse,
    WritingRiskAnalysisResponse,
)
from app.services.analysis_service import (
    get_document_reference_verifications,
    get_latest_analysis_for_document,
    run_document_analysis,
    verify_document_references,
)

router = APIRouter(prefix="/documents/{document_id}", tags=["Document Analysis"])


def _filter_findings(findings: list[dict] | None, modules: set[str]) -> list[FindingSchema]:
    if not findings:
        return []
    return [
        FindingSchema(**f)
        for f in findings
        if f.get("module_name") in modules
    ]


@router.post(
    "/analyze",
    response_model=DocumentAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
def trigger_document_analysis(
    document_id: uuid.UUID,
    payload: AnalyzeDocumentRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> DocumentAnalysisResponse:
    """Run Phase 3 research paper intelligence analysis for an uploaded document."""
    verify_ext = payload.verify_external_references if payload else False
    analysis = run_document_analysis(
        db,
        document_id,
        verify_external_references=verify_ext,
    )
    return DocumentAnalysisResponse.model_validate(analysis)


@router.get("/analysis", response_model=DocumentAnalysisResponse)
def get_document_analysis(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentAnalysisResponse:
    """Retrieve the latest complete Phase 3 analysis results for a document."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return DocumentAnalysisResponse.model_validate(analysis)


@router.get("/analysis/status", response_model=AnalysisStatusResponse)
def get_document_analysis_status(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> AnalysisStatusResponse:
    """Retrieve analysis status, timestamps, and error details."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return AnalysisStatusResponse.model_validate(analysis)


@router.get("/analysis/sections", response_model=SectionAnalysisResponse)
def get_section_analysis(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> SectionAnalysisResponse:
    """Retrieve paper structure and section-level content analysis."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return SectionAnalysisResponse(
        document_id=analysis.document_id,
        analysis_id=analysis.id,
        status=analysis.status,
        structure_result=analysis.structure_result,
        section_result=analysis.section_result,
        findings=_filter_findings(analysis.findings, {"structure", "section_content"}),
    )


@router.get("/analysis/figures-tables", response_model=FiguresTablesAnalysisResponse)
def get_figures_tables_analysis(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> FiguresTablesAnalysisResponse:
    """Retrieve figure and table extraction analysis."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return FiguresTablesAnalysisResponse(
        document_id=analysis.document_id,
        analysis_id=analysis.id,
        status=analysis.status,
        figures_tables_result=analysis.figures_tables_result,
        findings=_filter_findings(analysis.findings, {"figures_tables"}),
    )


@router.get("/analysis/cross-references", response_model=CrossReferencesAnalysisResponse)
def get_cross_references_analysis(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> CrossReferencesAnalysisResponse:
    """Retrieve figure and table cross-reference verification findings."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return CrossReferencesAnalysisResponse(
        document_id=analysis.document_id,
        analysis_id=analysis.id,
        status=analysis.status,
        cross_reference_result=analysis.cross_reference_result,
        findings=_filter_findings(analysis.findings, {"cross_references"}),
    )


@router.get("/analysis/citations", response_model=CitationsAnalysisResponse)
def get_citations_analysis(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> CitationsAnalysisResponse:
    """Retrieve in-text citation and reference-list verification findings."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return CitationsAnalysisResponse(
        document_id=analysis.document_id,
        analysis_id=analysis.id,
        status=analysis.status,
        citations_result=analysis.citations_result,
        references_result=analysis.references_result,
        findings=_filter_findings(analysis.findings, {"citations"}),
    )


@router.get("/analysis/writing-risk", response_model=WritingRiskAnalysisResponse)
def get_writing_risk_analysis(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> WritingRiskAnalysisResponse:
    """Retrieve explainable AI-writing risk indicator observations."""
    analysis = get_latest_analysis_for_document(db, document_id)
    return WritingRiskAnalysisResponse(
        document_id=analysis.document_id,
        analysis_id=analysis.id,
        status=analysis.status,
        writing_risk_result=analysis.writing_risk_result,
        findings=_filter_findings(analysis.findings, {"ai_writing"}),
    )


def _serialize_verification_row(row) -> dict:
    matched = row.matched_record if isinstance(row.matched_record, dict) else None
    identity_evidence = matched.get("_identity_evidence") if matched else None
    return {
        "id": str(row.id),
        "ref_id": row.ref_id,
        "ref_index": row.ref_index,
        "raw_text": row.raw_text,
        "extracted_title": row.extracted_title,
        "extracted_authors": row.extracted_authors,
        "extracted_year": row.extracted_year,
        "extracted_doi": row.extracted_doi,
        "verification_status": row.verification_status,
        "matched_record": matched,
        "identity_evidence": identity_evidence,
        "mismatched_fields": row.mismatched_fields or [],
        "source_provider": row.source_provider,
        "source_url": row.source_url,
        "doi_resolves": row.doi_resolves,
        "explanation": row.explanation,
        "providers_checked": row.providers_checked or [],
        "is_cached": row.is_cached,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
    }


@router.post("/references/verify")
def verify_all_document_references(
    document_id: uuid.UUID,
    use_cache: bool = True,
    retry_incomplete_only: bool = False,
    db: Session = Depends(get_db),
) -> dict:
    """Verify every extracted reference against Crossref, OpenAlex, Semantic Scholar, and DOI resolver."""
    result = verify_document_references(
        db,
        document_id,
        use_cache=use_cache,
        retry_incomplete_only=retry_incomplete_only,
    )
    return {
        "document_id": str(document_id),
        "summary": result["summary"],
        "items": [_serialize_verification_row(r) for r in result["items"]],
    }


@router.get("/references/verifications")
def list_document_reference_verifications(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> dict:
    """Retrieve persisted reference verification records and summary counts."""
    result = get_document_reference_verifications(db, document_id)
    return {
        "document_id": str(document_id),
        "summary": result["summary"],
        "items": [_serialize_verification_row(r) for r in result["items"]],
    }
