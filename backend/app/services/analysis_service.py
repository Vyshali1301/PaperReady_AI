from datetime import datetime, timezone
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.document_analysis import AnalysisStatus, DocumentAnalysis
from app.models.research_document import ProcessingStatus
from app.modules.ai_writing import analyze_writing_risk
from app.modules.citations import analyze_citations_and_references
from app.modules.figures_tables import analyze_figures_tables_and_crossrefs
from app.modules.structure import analyze_structure_and_sections
from app.services.anchor_service import anchor_phase3_findings
from app.services.document_service import get_document_by_id
from app.services.storage_service import StorageService

logger = get_logger(__name__)


def run_document_analysis(
    db: Session,
    document_id: uuid.UUID,
    *,
    verify_external_references: bool = False,
    storage: StorageService | None = None,
) -> DocumentAnalysis:
    """Execute Phase 3 analysis modules on an already-extracted ResearchDocument."""
    doc_record = get_document_by_id(db, document_id)

    if (
        doc_record.processing_status != ProcessingStatus.EXTRACTED.value
        or not doc_record.extracted_content
    ):
        raise AppError(
            "Document is not ready for analysis because extraction has not completed.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="document_not_extracted",
        )

    in_progress = db.execute(
        select(DocumentAnalysis).where(
            DocumentAnalysis.document_id == document_id,
            DocumentAnalysis.status == AnalysisStatus.PROCESSING.value,
        )
    ).scalar_one_or_none()
    if in_progress is not None:
        raise AppError(
            "An analysis run is already in progress for this document.",
            status_code=status.HTTP_409_CONFLICT,
            code="analysis_in_progress",
        )

    now = datetime.now(timezone.utc)
    analysis = DocumentAnalysis(
        id=uuid.uuid4(),
        document_id=document_id,
        analysis_version=settings.ANALYSIS_VERSION,
        status=AnalysisStatus.PROCESSING.value,
        started_at=now,
    )

    try:
        db.add(analysis)
        db.commit()
        db.refresh(analysis)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to create analysis record for %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to start document analysis.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    try:
        storage_service = storage or StorageService()
        raw_docx_bytes = (
            storage_service.read_original_bytes(doc_record.stored_filename)
            if doc_record.file_extension == ".docx"
            else None
        )
        extracted_content = doc_record.extracted_content

        # Modules A & B: Structure & Section Content
        structure_result, section_result, struct_findings = analyze_structure_and_sections(
            extracted_content
        )

        # Modules C & D: Figures, Tables & Cross-References
        fig_tbl_result, xref_result, fig_findings = analyze_figures_tables_and_crossrefs(
            extracted_content,
            raw_docx_bytes=raw_docx_bytes,
        )

        # Modules E & F: Citations & Reference-List
        citations_result, references_result, cite_findings = analyze_citations_and_references(
            extracted_content,
            structure_result=structure_result,
            verify_external=verify_external_references,
        )

        # Module G: AI-Writing Risk Indicators
        writing_risk_result, risk_findings = analyze_writing_risk(
            extracted_content,
            structure_result=structure_result,
        )

        all_findings = [
            *struct_findings,
            *fig_findings,
            *cite_findings,
            *risk_findings,
        ]

        analysis.structure_result = structure_result
        analysis.section_result = section_result
        analysis.figures_tables_result = fig_tbl_result
        analysis.cross_reference_result = xref_result
        analysis.citations_result = citations_result
        analysis.references_result = references_result
        analysis.writing_risk_result = writing_risk_result
        analysis.findings = all_findings
        anchor_phase3_findings(
            db,
            document=doc_record,
            analysis=analysis,
            findings=all_findings,
        )
        analysis.status = AnalysisStatus.COMPLETED.value
        analysis.completed_at = datetime.now(timezone.utc)
        analysis.error_message = None
    except Exception as exc:
        logger.warning("Phase 3 analysis failed for document %s: %s", document_id, exc)
        analysis.status = AnalysisStatus.FAILED.value
        analysis.completed_at = datetime.now(timezone.utc)
        analysis.error_message = f"Analysis failed during execution ({exc.__class__.__name__})."

    try:
        db.commit()
        db.refresh(analysis)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to persist analysis results for %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to save analysis results.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    return analysis


def get_latest_analysis_for_document(
    db: Session,
    document_id: uuid.UUID,
) -> DocumentAnalysis:
    """Return the most recent DocumentAnalysis for a document, or raise 404."""
    # Ensure document exists first
    get_document_by_id(db, document_id)

    analysis = db.execute(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.document_id == document_id)
        .order_by(DocumentAnalysis.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if analysis is None:
        raise AppError(
            "No analysis found for this document. Trigger POST /api/v1/documents/{document_id}/analyze first.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="analysis_not_found",
        )
    return analysis
