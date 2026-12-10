from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class CreateAssessmentRequest(BaseModel):
    document_id: uuid.UUID
    conference_id: uuid.UUID
    edition_id: uuid.UUID


class AssessmentEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    finding_id: uuid.UUID
    conference_evidence_id: uuid.UUID | None = None
    document_analysis_id: uuid.UUID | None = None
    evidence_type: str
    source_reference: str
    excerpt: str
    created_at: datetime


class ComplianceFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    conference_requirement_id: uuid.UUID | None = None
    rule_id: str
    rule_version: str
    category: str
    requirement_key: str
    status: str
    severity: str
    explanation: str
    actual_value: dict[str, Any] | None = None
    expected_value: dict[str, Any] | None = None
    comparison_details: dict[str, Any] | None = None
    limitation: str | None = None
    created_at: datetime
    evidence_items: list[AssessmentEvidenceResponse] = Field(default_factory=list)


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    finding_id: uuid.UUID
    rule_id: str
    rule_version: str
    priority: str
    affected_area: str
    suggested_action: str
    explanation: str
    supporting_evidence: list[str] | None = None
    created_at: datetime


class ReadinessAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    overall_category: str
    total_applicable: int
    pass_count: int
    issue_count: int
    warning_count: int
    unknown_count: int
    not_applicable_count: int
    critical_issues: list[str] | None = None
    unresolved_requirements: list[str] | None = None
    limitations: list[str] | None = None
    explanation: str
    rule_version: str
    created_at: datetime
    updated_at: datetime


class ComplianceAssessmentSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    document_analysis_id: uuid.UUID
    conference_id: uuid.UUID
    edition_id: uuid.UUID
    extraction_run_id: uuid.UUID | None = None
    rule_version: str
    status: str
    requirement_snapshot_count: int
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    readiness: ReadinessAssessmentResponse | None = None


class ComplianceAssessmentDetailResponse(ComplianceAssessmentSummaryResponse):
    requirement_snapshots: list[dict[str, Any]] | None = None
    findings: list[ComplianceFindingResponse] = Field(default_factory=list)
    recommendations: list[RecommendationResponse] = Field(default_factory=list)


class ComplianceAssessmentListResponse(BaseModel):
    items: list[ComplianceAssessmentSummaryResponse]
    total: int
    skip: int
    limit: int


class AssessmentComparisonResponse(BaseModel):
    baseline_assessment_id: str
    target_assessment_id: str
    readiness_change: dict[str, Any]
    new_findings: list[dict[str, Any]]
    resolved_findings: list[dict[str, Any]]
    changed_statuses: list[dict[str, Any]]
    added_recommendations: list[dict[str, Any]]
    removed_recommendations: list[dict[str, Any]]
    changed_requirement_snapshots: list[dict[str, Any]]


class ComplianceReportResponse(BaseModel):
    assessment_metadata: dict[str, Any]
    document: dict[str, Any]
    conference: dict[str, Any]
    requirement_snapshots: list[dict[str, Any]]
    findings_by_category: dict[str, list[dict[str, Any]]]
    recommendations_by_priority: dict[str, list[dict[str, Any]]]
    readiness: dict[str, Any] | None = None
    unknown_and_unevaluable: list[dict[str, Any]]
    evidence_references: list[dict[str, Any]]
    limitations: list[str]
