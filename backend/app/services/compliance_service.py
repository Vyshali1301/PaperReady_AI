from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.compliance import (
    AssessmentEvidence,
    AssessmentRunStatus,
    ComplianceAssessment,
    ComplianceFinding,
    ReadinessAssessment,
    Recommendation,
)
from app.models.conference import (
    ConferenceExtractionRun,
    ConferenceRequirement,
)
from app.models.document_analysis import AnalysisStatus, DocumentAnalysis
from app.models.research_document import ProcessingStatus
from app.modules.compliance import (
    build_compliance_report,
    compare_assessments,
    run_compliance_evaluation,
)
from app.services.anchor_service import anchor_compliance_findings
from app.services.conference_service import get_conference_by_id, get_edition_by_id
from app.services.document_service import get_document_by_id

logger = get_logger(__name__)


def create_and_run_assessment(
    db: Session,
    *,
    document_id: uuid.UUID,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
) -> ComplianceAssessment:
    """Validate inputs, run deterministic Phase 5 compliance evaluation, and persist snapshot."""
    doc = get_document_by_id(db, document_id)
    if doc.processing_status != ProcessingStatus.EXTRACTED.value or not doc.extracted_content:
        raise AppError(
            "Document is not ready for compliance assessment because DOCX extraction has not completed.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="document_not_extracted",
        )

    doc_analysis = db.execute(
        select(DocumentAnalysis)
        .where(
            DocumentAnalysis.document_id == document_id,
            DocumentAnalysis.status == AnalysisStatus.COMPLETED.value,
        )
        .order_by(DocumentAnalysis.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if doc_analysis is None:
        raise AppError(
            "A completed Phase 3 document analysis is required before compliance assessment.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="document_analysis_required",
        )

    get_conference_by_id(db, conference_id)
    get_edition_by_id(db, conference_id, edition_id)

    in_progress = db.execute(
        select(ComplianceAssessment).where(
            ComplianceAssessment.document_id == document_id,
            ComplianceAssessment.edition_id == edition_id,
            ComplianceAssessment.status == AssessmentRunStatus.PROCESSING.value,
        )
    ).scalar_one_or_none()
    if in_progress is not None:
        raise AppError(
            "A compliance assessment is already in progress for this document and conference edition.",
            status_code=status.HTTP_409_CONFLICT,
            code="assessment_in_progress",
        )

    latest_run = db.execute(
        select(ConferenceExtractionRun)
        .where(ConferenceExtractionRun.edition_id == edition_id)
        .order_by(ConferenceExtractionRun.run_number.desc())
        .limit(1)
    ).scalar_one_or_none()

    current_requirements = list(
        db.execute(
            select(ConferenceRequirement)
            .options(selectinload(ConferenceRequirement.evidence_items))
            .where(
                ConferenceRequirement.edition_id == edition_id,
                ConferenceRequirement.is_current.is_(True),
            )
            .order_by(ConferenceRequirement.created_at.asc())
        ).scalars()
    )

    now = datetime.now(timezone.utc)
    assessment = ComplianceAssessment(
        id=uuid.uuid4(),
        document_id=document_id,
        document_analysis_id=doc_analysis.id,
        conference_id=conference_id,
        edition_id=edition_id,
        extraction_run_id=latest_run.id if latest_run else None,
        rule_version=settings.COMPLIANCE_RULE_VERSION,
        status=AssessmentRunStatus.PROCESSING.value,
        started_at=now,
    )

    try:
        db.add(assessment)
        db.commit()
        db.refresh(assessment)
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            "A compliance assessment is already in progress for this document and conference edition.",
            status_code=status.HTTP_409_CONFLICT,
            code="assessment_in_progress",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating compliance assessment: %s", exc.__class__.__name__)
        raise AppError(
            "Unable to start compliance assessment.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    try:
        result = run_compliance_evaluation(
            document=doc,
            document_analysis=doc_analysis,
            conference_requirements=current_requirements,
            latest_extraction_run=latest_run,
            rule_version=settings.COMPLIANCE_RULE_VERSION,
        )

        assessment.requirement_snapshots = result["requirement_snapshots"]
        assessment.requirement_snapshot_count = len(result["requirement_snapshots"])

        persisted_findings: list[ComplianceFinding] = []
        for f_data in result["findings"]:
            req_uuid = (
                uuid.UUID(f_data["conference_requirement_id"])
                if f_data.get("conference_requirement_id")
                else None
            )
            finding_obj = ComplianceFinding(
                id=uuid.uuid4(),
                assessment_id=assessment.id,
                conference_requirement_id=req_uuid,
                rule_id=f_data["rule_id"],
                rule_version=f_data["rule_version"],
                category=f_data["category"],
                requirement_key=f_data["requirement_key"],
                status=f_data["status"],
                severity=f_data["severity"],
                explanation=f_data["explanation"],
                actual_value=f_data.get("actual_value"),
                expected_value=f_data.get("expected_value"),
                comparison_details=f_data.get("comparison_details"),
                limitation=f_data.get("limitation"),
            )
            db.add(finding_obj)
            persisted_findings.append(finding_obj)

            for ev_data in f_data.get("evidence_items", []):
                conf_ev_uuid = (
                    uuid.UUID(ev_data["conference_evidence_id"])
                    if ev_data.get("conference_evidence_id")
                    else None
                )
                doc_an_uuid = (
                    uuid.UUID(ev_data["document_analysis_id"])
                    if ev_data.get("document_analysis_id")
                    else None
                )
                db.add(
                    AssessmentEvidence(
                        id=uuid.uuid4(),
                        finding_id=finding_obj.id,
                        conference_evidence_id=conf_ev_uuid,
                        document_analysis_id=doc_an_uuid,
                        evidence_type=ev_data["evidence_type"],
                        source_reference=ev_data["source_reference"],
                        excerpt=ev_data["excerpt"],
                    )
                )

        db.flush()
        anchor_compliance_findings(
            db,
            document=doc,
            assessment_id=assessment.id,
            findings=persisted_findings,
        )

        for rec_data in result["recommendations"]:
            target_finding = persisted_findings[rec_data["finding_index"]]
            db.add(
                Recommendation(
                    id=uuid.uuid4(),
                    assessment_id=assessment.id,
                    finding_id=target_finding.id,
                    rule_id=rec_data["rule_id"],
                    rule_version=rec_data["rule_version"],
                    priority=rec_data["priority"],
                    affected_area=rec_data["affected_area"],
                    suggested_action=rec_data["suggested_action"],
                    explanation=rec_data["explanation"],
                    supporting_evidence=rec_data.get("supporting_evidence"),
                )
            )

        r_data = result["readiness"]
        db.add(
            ReadinessAssessment(
                id=uuid.uuid4(),
                assessment_id=assessment.id,
                overall_category=r_data["overall_category"],
                total_applicable=r_data["total_applicable"],
                pass_count=r_data["pass_count"],
                issue_count=r_data["issue_count"],
                warning_count=r_data["warning_count"],
                unknown_count=r_data["unknown_count"],
                not_applicable_count=r_data["not_applicable_count"],
                critical_issues=r_data["critical_issues"],
                unresolved_requirements=r_data["unresolved_requirements"],
                limitations=r_data["limitations"],
                explanation=r_data["explanation"],
                rule_version=r_data["rule_version"],
            )
        )

        assessment.status = AssessmentRunStatus.COMPLETED.value
        assessment.completed_at = datetime.now(timezone.utc)
        assessment.error_message = None
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Compliance assessment failed for %s: %s", assessment.id, exc)
        # Never leave assessment permanently PROCESSING after handled failure
        failed_obj = db.get(ComplianceAssessment, assessment.id)
        if failed_obj is not None:
            failed_obj.status = AssessmentRunStatus.FAILED.value
            failed_obj.completed_at = datetime.now(timezone.utc)
            failed_obj.error_message = f"Assessment failed ({exc.__class__.__name__})."
            db.commit()
            return get_assessment_by_id(db, failed_obj.id)
        raise AppError(
            "Compliance assessment failed.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="assessment_failed",
        ) from exc

    return get_assessment_by_id(db, assessment.id)


def list_assessments(
    db: Session,
    *,
    skip: int = 0,
    limit: int = 20,
    document_id: uuid.UUID | None = None,
    edition_id: uuid.UUID | None = None,
) -> tuple[list[ComplianceAssessment], int]:
    count_stmt = select(func.count()).select_from(ComplianceAssessment)
    list_stmt = select(ComplianceAssessment).options(selectinload(ComplianceAssessment.readiness))

    if document_id is not None:
        count_stmt = count_stmt.where(ComplianceAssessment.document_id == document_id)
        list_stmt = list_stmt.where(ComplianceAssessment.document_id == document_id)
    if edition_id is not None:
        count_stmt = count_stmt.where(ComplianceAssessment.edition_id == edition_id)
        list_stmt = list_stmt.where(ComplianceAssessment.edition_id == edition_id)

    total = db.execute(count_stmt).scalar_one()
    items = list(
        db.execute(
            list_stmt.order_by(ComplianceAssessment.created_at.desc()).offset(skip).limit(limit)
        ).scalars()
    )
    return items, total


def get_assessment_by_id(db: Session, assessment_id: uuid.UUID) -> ComplianceAssessment:
    assessment = db.execute(
        select(ComplianceAssessment)
        .options(
            selectinload(ComplianceAssessment.readiness),
            selectinload(ComplianceAssessment.findings).selectinload(ComplianceFinding.evidence_items),
            selectinload(ComplianceAssessment.recommendations),
        )
        .where(ComplianceAssessment.id == assessment_id)
    ).scalar_one_or_none()
    if assessment is None:
        raise AppError(
            "Compliance assessment not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="assessment_not_found",
        )
    return assessment


def compare_two_assessments(
    db: Session,
    *,
    baseline_id: uuid.UUID,
    target_id: uuid.UUID,
) -> dict[str, Any]:
    baseline = get_assessment_by_id(db, baseline_id)
    target = get_assessment_by_id(db, target_id)
    return compare_assessments(baseline, target)


def generate_assessment_report(db: Session, assessment_id: uuid.UUID) -> dict[str, Any]:
    assessment = get_assessment_by_id(db, assessment_id)
    doc = get_document_by_id(db, assessment.document_id)
    conf = get_conference_by_id(db, assessment.conference_id)
    edition = get_edition_by_id(db, assessment.conference_id, assessment.edition_id)
    return build_compliance_report(
        assessment=assessment,
        document=doc,
        conference=conf,
        edition=edition,
    )
