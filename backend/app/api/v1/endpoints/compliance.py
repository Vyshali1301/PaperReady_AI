import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.compliance import (
    AssessmentComparisonResponse,
    AssessmentEvidenceResponse,
    ComplianceAssessmentDetailResponse,
    ComplianceAssessmentListResponse,
    ComplianceAssessmentSummaryResponse,
    ComplianceFindingResponse,
    ComplianceReportResponse,
    CreateAssessmentRequest,
    ReadinessAssessmentResponse,
    RecommendationResponse,
)
from app.services.compliance_service import (
    compare_two_assessments,
    create_and_run_assessment,
    generate_assessment_report,
    get_assessment_by_id,
    list_assessments,
)

router = APIRouter(prefix="/compliance/assessments", tags=["Compliance & Readiness"])


@router.post(
    "",
    response_model=ComplianceAssessmentDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_compliance_assessment(
    payload: CreateAssessmentRequest,
    db: Session = Depends(get_db),
) -> ComplianceAssessmentDetailResponse:
    assessment = create_and_run_assessment(
        db,
        document_id=payload.document_id,
        conference_id=payload.conference_id,
        edition_id=payload.edition_id,
    )
    return ComplianceAssessmentDetailResponse.model_validate(assessment)


@router.get("", response_model=ComplianceAssessmentListResponse)
def list_compliance_assessments(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    document_id: uuid.UUID | None = Query(default=None),
    edition_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ComplianceAssessmentListResponse:
    items, total = list_assessments(
        db,
        skip=skip,
        limit=limit,
        document_id=document_id,
        edition_id=edition_id,
    )
    return ComplianceAssessmentListResponse(
        items=[ComplianceAssessmentSummaryResponse.model_validate(i) for i in items],
        total=total,
        skip=skip,
        limit=limit,
    )


# Static route MUST be mounted before /{assessment_id} so "compare" is not parsed as UUID
@router.get("/compare", response_model=AssessmentComparisonResponse)
def compare_compliance_assessments(
    baseline_id: uuid.UUID = Query(...),
    target_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
) -> AssessmentComparisonResponse:
    diff = compare_two_assessments(db, baseline_id=baseline_id, target_id=target_id)
    return AssessmentComparisonResponse(**diff)


@router.get("/{assessment_id}", response_model=ComplianceAssessmentDetailResponse)
def get_compliance_assessment(
    assessment_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ComplianceAssessmentDetailResponse:
    assessment = get_assessment_by_id(db, assessment_id)
    return ComplianceAssessmentDetailResponse.model_validate(assessment)


@router.get("/{assessment_id}/findings", response_model=list[ComplianceFindingResponse])
def get_assessment_findings(
    assessment_id: uuid.UUID,
    finding_status: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ComplianceFindingResponse]:
    assessment = get_assessment_by_id(db, assessment_id)
    findings = assessment.findings
    if finding_status:
        findings = [f for f in findings if f.status == finding_status]
    if category:
        findings = [f for f in findings if f.category == category]
    return [ComplianceFindingResponse.model_validate(f) for f in findings]


@router.get("/{assessment_id}/recommendations", response_model=list[RecommendationResponse])
def get_assessment_recommendations(
    assessment_id: uuid.UUID,
    priority: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RecommendationResponse]:
    assessment = get_assessment_by_id(db, assessment_id)
    recs = assessment.recommendations
    if priority:
        recs = [r for r in recs if r.priority == priority]
    return [RecommendationResponse.model_validate(r) for r in recs]


@router.get("/{assessment_id}/readiness", response_model=ReadinessAssessmentResponse)
def get_assessment_readiness(
    assessment_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ReadinessAssessmentResponse:
    assessment = get_assessment_by_id(db, assessment_id)
    if assessment.readiness is None:
        from app.core.exceptions import AppError
        raise AppError(
            "Readiness assessment is not available for this assessment.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="readiness_not_found",
        )
    return ReadinessAssessmentResponse.model_validate(assessment.readiness)


@router.get("/{assessment_id}/evidence", response_model=list[AssessmentEvidenceResponse])
def get_assessment_evidence(
    assessment_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[AssessmentEvidenceResponse]:
    assessment = get_assessment_by_id(db, assessment_id)
    all_evidence = [ev for f in assessment.findings for ev in f.evidence_items]
    return [AssessmentEvidenceResponse.model_validate(ev) for ev in all_evidence]


@router.get("/{assessment_id}/report", response_model=ComplianceReportResponse)
def get_assessment_report(
    assessment_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ComplianceReportResponse:
    report = generate_assessment_report(db, assessment_id)
    return ComplianceReportResponse(**report)
