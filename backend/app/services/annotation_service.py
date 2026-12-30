from collections import Counter
from datetime import datetime, timezone
import os
from typing import Any
import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.annotation import (
    AnnotationStatus,
    ArtifactStatus,
    ArtifactType,
    FindingAnnotation,
    GeneratedArtifact,
    VALID_ARTIFACT_TRANSITIONS,
)
from app.models.compliance import ComplianceAssessment
from app.models.document_analysis import AnalysisStatus, DocumentAnalysis
from app.models.location_anchor import DocumentLocationAnchor
from app.modules.annotations import (
    AnnotationInput,
    AnnotationOutcome,
    PdfAnnotationInputError,
    generate_annotated_docx,
    generate_annotated_pdf,
)
from app.services.document_service import get_document_by_id
from app.services.storage_service import StorageService

logger = get_logger(__name__)


def _build_reviewed_filename(original_filename: str, ext: str) -> str:
    base_name = os.path.basename(original_filename or "manuscript")
    stem, _ = os.path.splitext(base_name)
    safe_stem = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (stem or "manuscript")).strip("_")
    safe_stem = safe_stem or "manuscript"
    return f"{safe_stem}_reviewed{ext}"


def transition_artifact_status(
    artifact: GeneratedArtifact,
    next_status: str,
    *,
    error_message: str | None = None,
) -> None:
    """Validate and apply an artifact lifecycle state transition."""
    allowed = VALID_ARTIFACT_TRANSITIONS.get(artifact.status, set())
    if next_status not in allowed:
        raise ValueError(
            f"Invalid artifact status transition: {artifact.status} -> {next_status}"
        )
    artifact.status = next_status
    if next_status == ArtifactStatus.COMPLETED.value:
        artifact.completed_at = datetime.now(timezone.utc)
        artifact.error_message = None
    elif next_status == ArtifactStatus.FAILED.value:
        artifact.error_message = error_message


def _resolve_annotation_context(
    db: Session,
    *,
    document_id: uuid.UUID,
    analysis_id: uuid.UUID | None,
    assessment_id: uuid.UUID | None,
) -> tuple[DocumentAnalysis | None, ComplianceAssessment | None, list[AnnotationInput]]:
    """Resolve completed analysis/assessment and build normalized AnnotationInput items."""
    analysis_obj: DocumentAnalysis | None = None
    if analysis_id is not None:
        analysis_obj = db.execute(
            select(DocumentAnalysis).where(
                DocumentAnalysis.id == analysis_id,
                DocumentAnalysis.document_id == document_id,
            )
        ).scalar_one_or_none()
        if analysis_obj is None:
            raise AppError(
                "Analysis not found for this document.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="analysis_not_found",
            )
    else:
        analysis_obj = db.execute(
            select(DocumentAnalysis)
            .where(
                DocumentAnalysis.document_id == document_id,
                DocumentAnalysis.status == AnalysisStatus.COMPLETED.value,
            )
            .order_by(DocumentAnalysis.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()

    assessment_obj: ComplianceAssessment | None = None
    if assessment_id is not None:
        assessment_obj = db.execute(
            select(ComplianceAssessment).where(
                ComplianceAssessment.id == assessment_id,
                ComplianceAssessment.document_id == document_id,
            )
        ).scalar_one_or_none()
        if assessment_obj is None:
            raise AppError(
                "Compliance assessment not found for this document.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="assessment_not_found",
            )

    if analysis_obj is None and assessment_obj is None:
        raise AppError(
            "At least one completed document analysis or compliance assessment is required before generating annotations.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="analysis_required",
        )

    phase3_map: dict[str, dict[str, Any]] = {}
    if analysis_obj and analysis_obj.findings:
        for f in analysis_obj.findings:
            fid = f.get("finding_id")
            if fid:
                phase3_map[fid] = f

    phase5_map: dict[str, Any] = {}
    if assessment_obj:
        for f in assessment_obj.findings:
            phase5_map[str(f.id)] = f

    anchor_stmt = select(DocumentLocationAnchor).where(
        DocumentLocationAnchor.document_id == document_id
    )
    if analysis_obj and assessment_obj:
        anchor_stmt = anchor_stmt.where(
            (DocumentLocationAnchor.document_analysis_id == analysis_obj.id)
            | (DocumentLocationAnchor.compliance_assessment_id == assessment_obj.id)
        )
    elif analysis_obj:
        anchor_stmt = anchor_stmt.where(
            DocumentLocationAnchor.document_analysis_id == analysis_obj.id
        )
    elif assessment_obj:
        anchor_stmt = anchor_stmt.where(
            DocumentLocationAnchor.compliance_assessment_id == assessment_obj.id
        )

    anchors = list(db.execute(anchor_stmt.order_by(DocumentLocationAnchor.created_at.asc())).scalars())

    inputs: list[AnnotationInput] = []
    seen_anchor_targets: set[tuple[str, str, int | None, int | None, str | None]] = set()
    included_phase3_ids: set[str] = set()
    for a in anchors:
        target_key = (a.finding_id, a.analysis_module, a.paragraph_index, a.page_number, a.exact_excerpt)
        if target_key in seen_anchor_targets:
            continue
        if a.finding_id in phase3_map:
            f = phase3_map[a.finding_id]
            title = f.get("short_description") or a.finding_id
            explanation = f.get("detailed_explanation") or title
            ev_list = f.get("evidence") or []
            evidence = "; ".join(str(x) for x in ev_list[:2]) if ev_list else None
            suggested = f.get("suggested_action")
            f_status = f.get("status", a.issue_category)
            included_phase3_ids.add(a.finding_id)
        elif a.finding_id in phase5_map:
            cf = phase5_map[a.finding_id]
            if cf.category == "intrinsic_manuscript_quality" and cf.requirement_key in included_phase3_ids:
                continue
            title = cf.requirement_key
            explanation = cf.explanation
            evidence = a.exact_excerpt
            suggested = None
            f_status = cf.status
        else:
            title = a.finding_id
            explanation = a.explanation
            evidence = a.exact_excerpt
            suggested = None
            f_status = a.issue_category

        seen_anchor_targets.add(target_key)
        inputs.append(
            AnnotationInput(
                anchor_id=str(a.id),
                finding_id=a.finding_id,
                analysis_module=a.analysis_module,
                title=title,
                explanation=explanation,
                evidence=evidence,
                suggested_action=suggested,
                severity=a.severity,
                finding_status=f_status,
                matching_method=a.matching_method,
                matching_confidence=a.matching_confidence,
                paragraph_index=a.paragraph_index,
                table_index=a.table_index,
                table_row_index=a.table_row_index,
                table_col_index=a.table_col_index,
                char_start=a.char_start,
                char_end=a.char_end,
                exact_excerpt=a.exact_excerpt,
                page_number=a.page_number,
                block_index=a.block_index,
                bbox=a.bbox,
            )
        )

    return analysis_obj, assessment_obj, inputs


def _persist_annotation_outcomes(
    db: Session,
    *,
    document_id: uuid.UUID,
    artifact: GeneratedArtifact,
    outcomes: list[AnnotationOutcome],
) -> None:
    for out in outcomes:
        db.add(
            FindingAnnotation(
                id=uuid.uuid4(),
                document_id=document_id,
                artifact_id=artifact.id,
                anchor_id=uuid.UUID(out.anchor_id) if out.anchor_id else None,
                finding_id=out.finding_id,
                analysis_module=out.analysis_module,
                annotation_type=out.annotation_type,
                annotation_status=out.annotation_status,
                exact_excerpt=out.exact_excerpt,
                comment_text=out.comment_text,
                highlight_color=out.highlight_color,
                page_number=out.page_number,
                bbox=out.bbox,
                severity=out.severity,
                match_method=out.match_method,
                confidence=out.confidence,
                reason=out.reason,
            )
        )


def generate_reviewed_artifact(
    db: Session,
    *,
    document_id: uuid.UUID,
    target_artifact_type: str | None = None,
    analysis_id: uuid.UUID | None = None,
    assessment_id: uuid.UUID | None = None,
    force_regenerate: bool = False,
    storage: StorageService | None = None,
) -> GeneratedArtifact:
    """
    Unified orchestrator for generating reviewed DOCX or PDF artifacts.
    Enforces lifecycle transitions, duplicate-request protection, version tracking,
    and safe cleanup on failure without ever modifying original uploaded files.
    """
    doc_record = get_document_by_id(db, document_id)
    ext = doc_record.file_extension.lower()

    if target_artifact_type is None:
        if ext == ".docx":
            resolved_type = ArtifactType.ANNOTATED_DOCX.value
        elif ext == ".pdf":
            resolved_type = ArtifactType.ANNOTATED_PDF.value
        else:
            raise AppError(
                f"Annotation generation is not supported for '{ext}' files.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="unsupported_format_for_annotation",
            )
    else:
        resolved_type = target_artifact_type
        if resolved_type == ArtifactType.ANNOTATED_DOCX.value and ext != ".docx":
            raise AppError(
                "DOCX annotation generation is only supported for .docx manuscripts.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="unsupported_format_for_docx_annotation",
            )
        if resolved_type == ArtifactType.ANNOTATED_PDF.value and ext != ".pdf":
            raise AppError(
                "PDF annotation generation is only supported for .pdf manuscripts.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="unsupported_format_for_pdf_annotation",
            )

    storage_service = storage or StorageService()
    original_bytes = storage_service.read_original_bytes(doc_record.stored_filename)
    if not original_bytes:
        raise AppError(
            "Original manuscript file could not be read from storage.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="original_file_missing",
        )

    analysis_obj, assessment_obj, inputs = _resolve_annotation_context(
        db,
        document_id=document_id,
        analysis_id=analysis_id,
        assessment_id=assessment_id,
    )
    resolved_analysis_id = analysis_obj.id if analysis_obj else None
    resolved_assessment_id = assessment_obj.id if assessment_obj else None

    # Guard against concurrent in-flight generation for the same target
    in_flight = db.execute(
        select(GeneratedArtifact).where(
            GeneratedArtifact.document_id == document_id,
            GeneratedArtifact.artifact_type == resolved_type,
            GeneratedArtifact.status.in_(
                [ArtifactStatus.PENDING.value, ArtifactStatus.GENERATING.value]
            ),
        )
    ).scalar_one_or_none()
    if in_flight is not None:
        raise AppError(
            "An artifact generation job is already in progress for this document.",
            status_code=status.HTTP_409_CONFLICT,
            code="artifact_generation_in_progress",
        )

    # Avoid duplicate generation for repeated identical requests unless force_regenerate=True
    if not force_regenerate:
        existing_completed = db.execute(
            select(GeneratedArtifact)
            .where(
                GeneratedArtifact.document_id == document_id,
                GeneratedArtifact.artifact_type == resolved_type,
                GeneratedArtifact.document_analysis_id == resolved_analysis_id,
                GeneratedArtifact.compliance_assessment_id == resolved_assessment_id,
                GeneratedArtifact.status == ArtifactStatus.COMPLETED.value,
            )
            .order_by(GeneratedArtifact.version_number.desc(), GeneratedArtifact.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if (
            existing_completed is not None
            and existing_completed.stored_filename
            and storage_service.read_processed_bytes(existing_completed.stored_filename) is not None
        ):
            return existing_completed

    max_version = db.execute(
        select(func.max(GeneratedArtifact.version_number)).where(
            GeneratedArtifact.document_id == document_id,
            GeneratedArtifact.artifact_type == resolved_type,
        )
    ).scalar_one_or_none()
    next_version = int(max_version or 0) + 1

    out_ext = ".docx" if resolved_type == ArtifactType.ANNOTATED_DOCX.value else ".pdf"
    artifact = GeneratedArtifact(
        id=uuid.uuid4(),
        document_id=document_id,
        document_analysis_id=resolved_analysis_id,
        compliance_assessment_id=resolved_assessment_id,
        artifact_type=resolved_type,
        status=ArtifactStatus.PENDING.value,
        version_number=next_version,
        download_filename=_build_reviewed_filename(doc_record.original_filename, out_ext),
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)

    transition_artifact_status(artifact, ArtifactStatus.GENERATING.value)
    db.commit()

    saved_filename: str | None = None
    try:
        if resolved_type == ArtifactType.ANNOTATED_DOCX.value:
            docx_res = generate_annotated_docx(original_bytes, inputs)
            out_bytes = docx_res.docx_bytes
            file_size = docx_res.file_size
            file_hash = docx_res.file_hash
            applied_count = docx_res.applied_count
            skipped_count = docx_res.skipped_count
            outcomes = docx_res.outcomes
        else:
            pdf_res = generate_annotated_pdf(
                original_bytes,
                inputs,
                extracted_content=doc_record.extracted_content,
            )
            out_bytes = pdf_res.pdf_bytes
            file_size = pdf_res.file_size
            file_hash = pdf_res.file_hash
            applied_count = pdf_res.applied_count
            skipped_count = pdf_res.skipped_count
            outcomes = pdf_res.outcomes

        saved_filename = storage_service.save_processed(artifact.id, out_bytes, out_ext)
        artifact.stored_filename = saved_filename
        artifact.file_size = file_size
        artifact.file_hash = file_hash
        artifact.applied_count = applied_count
        artifact.skipped_count = skipped_count
        transition_artifact_status(artifact, ArtifactStatus.COMPLETED.value)
        _persist_annotation_outcomes(
            db,
            document_id=document_id,
            artifact=artifact,
            outcomes=outcomes,
        )
        db.commit()
        db.refresh(artifact)
        return artifact
    except PdfAnnotationInputError as exc:
        db.rollback()
        if saved_filename:
            storage_service.delete_processed(saved_filename)
        logger.warning("Invalid/encrypted PDF for annotation %s: %s", document_id, exc)
        failed_art = db.get(GeneratedArtifact, artifact.id)
        if failed_art is not None:
            transition_artifact_status(
                failed_art,
                ArtifactStatus.FAILED.value,
                error_message="The uploaded PDF is invalid, corrupted, or encrypted.",
            )
            db.commit()
        raise AppError(
            str(exc),
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_or_encrypted_pdf",
        ) from exc
    except Exception as exc:
        db.rollback()
        if saved_filename:
            storage_service.delete_processed(saved_filename)
        logger.warning("%s annotation failed for %s: %s", resolved_type, document_id, exc)
        failed_art = db.get(GeneratedArtifact, artifact.id)
        if failed_art is not None:
            transition_artifact_status(
                failed_art,
                ArtifactStatus.FAILED.value,
                error_message=f"Annotated {out_ext.lstrip('.').upper()} generation failed.",
            )
            db.commit()
        err_code = (
            "docx_annotation_failed"
            if resolved_type == ArtifactType.ANNOTATED_DOCX.value
            else "pdf_annotation_failed"
        )
        raise AppError(
            f"Unable to generate annotated {out_ext.lstrip('.').upper()} manuscript.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code=err_code,
        ) from exc


def generate_reviewed_docx(
    db: Session,
    *,
    document_id: uuid.UUID,
    analysis_id: uuid.UUID | None = None,
    assessment_id: uuid.UUID | None = None,
    force_regenerate: bool = False,
    storage: StorageService | None = None,
) -> GeneratedArtifact:
    """Generate a separate reviewed DOCX with highlights & Word comments, never modifying original."""
    return generate_reviewed_artifact(
        db,
        document_id=document_id,
        target_artifact_type=ArtifactType.ANNOTATED_DOCX.value,
        analysis_id=analysis_id,
        assessment_id=assessment_id,
        force_regenerate=force_regenerate,
        storage=storage,
    )


def generate_reviewed_pdf(
    db: Session,
    *,
    document_id: uuid.UUID,
    analysis_id: uuid.UUID | None = None,
    assessment_id: uuid.UUID | None = None,
    force_regenerate: bool = False,
    storage: StorageService | None = None,
) -> GeneratedArtifact:
    """Generate a separate reviewed PDF with PyMuPDF highlights & popup comments, never modifying original."""
    return generate_reviewed_artifact(
        db,
        document_id=document_id,
        target_artifact_type=ArtifactType.ANNOTATED_PDF.value,
        analysis_id=analysis_id,
        assessment_id=assessment_id,
        force_regenerate=force_regenerate,
        storage=storage,
    )


def list_artifacts_for_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    artifact_type: str | None = None,
) -> list[GeneratedArtifact]:
    get_document_by_id(db, document_id)
    stmt = select(GeneratedArtifact).where(GeneratedArtifact.document_id == document_id)
    if artifact_type is not None:
        stmt = stmt.where(GeneratedArtifact.artifact_type == artifact_type)
    stmt = stmt.order_by(GeneratedArtifact.created_at.desc(), GeneratedArtifact.version_number.desc())
    return list(db.execute(stmt).scalars())


def list_annotations_for_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    skipped_only: bool = False,
    artifact_type: str | None = None,
    artifact_id: uuid.UUID | None = None,
    analysis_module: str | None = None,
) -> list[FindingAnnotation]:
    get_document_by_id(db, document_id)
    if artifact_id is not None:
        get_artifact_for_document(db, document_id=document_id, artifact_id=artifact_id)
    stmt = select(FindingAnnotation).where(FindingAnnotation.document_id == document_id)
    if artifact_id is not None:
        stmt = stmt.where(FindingAnnotation.artifact_id == artifact_id)
    if artifact_type is not None:
        stmt = stmt.join(
            GeneratedArtifact,
            FindingAnnotation.artifact_id == GeneratedArtifact.id,
        ).where(GeneratedArtifact.artifact_type == artifact_type)
    if analysis_module is not None:
        stmt = stmt.where(FindingAnnotation.analysis_module == analysis_module)
    if skipped_only:
        stmt = stmt.where(FindingAnnotation.annotation_status != AnnotationStatus.APPLIED.value)
    stmt = stmt.order_by(FindingAnnotation.created_at.desc())
    return list(db.execute(stmt).scalars())


def get_artifact_annotations_by_module(
    db: Session,
    *,
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
) -> dict[str, list[FindingAnnotation]]:
    items = list_annotations_for_document(
        db,
        document_id=document_id,
        artifact_id=artifact_id,
    )
    grouped: dict[str, list[FindingAnnotation]] = {}
    for item in items:
        grouped.setdefault(item.analysis_module, []).append(item)
    return grouped


def get_artifact_for_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
) -> GeneratedArtifact:
    get_document_by_id(db, document_id)
    artifact = db.execute(
        select(GeneratedArtifact).where(
            GeneratedArtifact.id == artifact_id,
            GeneratedArtifact.document_id == document_id,
        )
    ).scalar_one_or_none()
    if artifact is None:
        raise AppError(
            "Generated artifact not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="artifact_not_found",
        )
    return artifact


def get_artifact_summary(
    db: Session,
    *,
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
) -> dict[str, Any]:
    artifact = get_artifact_for_document(db, document_id=document_id, artifact_id=artifact_id)
    annotations = list_annotations_for_document(
        db,
        document_id=document_id,
        artifact_id=artifact.id,
    )
    counts_by_status = dict(Counter(a.annotation_status for a in annotations))
    counts_by_severity = dict(Counter(a.severity for a in annotations))
    counts_by_module = dict(Counter(a.analysis_module for a in annotations))
    skipped = [a for a in annotations if a.annotation_status != AnnotationStatus.APPLIED.value]
    unsupported_count = sum(
        1 for a in annotations if a.annotation_status == AnnotationStatus.SKIPPED_UNSUPPORTED.value
    )
    return {
        "artifact_id": artifact.id,
        "document_id": document_id,
        "artifact_type": artifact.artifact_type,
        "status": artifact.status,
        "version_number": artifact.version_number,
        "download_filename": artifact.download_filename,
        "total_eligible_findings": len(annotations),
        "applied_count": artifact.applied_count,
        "skipped_count": artifact.skipped_count,
        "unsupported_locations_count": unsupported_count,
        "counts_by_status": counts_by_status,
        "counts_by_severity": counts_by_severity,
        "counts_by_module": counts_by_module,
        "skipped_reasons": [
            {
                "finding_id": a.finding_id,
                "analysis_module": a.analysis_module,
                "annotation_status": a.annotation_status,
                "severity": a.severity,
                "page_number": a.page_number,
                "reason": a.reason,
            }
            for a in skipped
        ],
        "created_at": artifact.created_at,
        "completed_at": artifact.completed_at,
    }


def read_artifact_download(
    db: Session,
    *,
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    storage: StorageService | None = None,
) -> tuple[GeneratedArtifact, bytes]:
    artifact = get_artifact_for_document(db, document_id=document_id, artifact_id=artifact_id)
    if artifact.status != ArtifactStatus.COMPLETED.value or not artifact.stored_filename:
        raise AppError(
            "Generated artifact is not ready for download.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="artifact_not_ready",
        )
    storage_service = storage or StorageService()
    raw_bytes = storage_service.read_processed_bytes(artifact.stored_filename)
    if raw_bytes is None:
        raise AppError(
            "Generated artifact file is missing from storage.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="artifact_file_missing",
        )
    return artifact, raw_bytes
