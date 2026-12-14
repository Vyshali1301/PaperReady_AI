from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict


class GenerateAnnotationArtifactRequest(BaseModel):
    analysis_id: uuid.UUID | None = None
    assessment_id: uuid.UUID | None = None
    force_regenerate: bool = False


class GenerateAnnotatedDocxRequest(GenerateAnnotationArtifactRequest):
    pass


class GenerateAnnotatedPdfRequest(GenerateAnnotationArtifactRequest):
    pass


class FindingAnnotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    artifact_id: uuid.UUID | None = None
    anchor_id: uuid.UUID | None = None
    finding_id: str
    analysis_module: str
    annotation_type: str
    annotation_status: str
    exact_excerpt: str | None = None
    comment_text: str | None = None
    highlight_color: str | None = None
    page_number: int | None = None
    bbox: list[float] | None = None
    severity: str
    match_method: str
    confidence: float
    reason: str | None = None
    created_at: datetime


class GeneratedArtifactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    document_analysis_id: uuid.UUID | None = None
    compliance_assessment_id: uuid.UUID | None = None
    artifact_type: str
    status: str
    version_number: int
    download_filename: str
    file_size: int | None = None
    file_hash: str | None = None
    applied_count: int
    skipped_count: int
    error_message: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ArtifactListResponse(BaseModel):
    document_id: uuid.UUID
    total: int
    items: list[GeneratedArtifactResponse]


class SkippedAnnotationSummaryItem(BaseModel):
    finding_id: str
    analysis_module: str
    annotation_status: str
    severity: str
    page_number: int | None = None
    reason: str | None = None


class ArtifactSummaryResponse(BaseModel):
    artifact_id: uuid.UUID
    document_id: uuid.UUID
    artifact_type: str
    status: str
    version_number: int
    download_filename: str
    total_eligible_findings: int
    applied_count: int
    skipped_count: int
    unsupported_locations_count: int
    counts_by_status: dict[str, int]
    counts_by_severity: dict[str, int]
    counts_by_module: dict[str, int]
    skipped_reasons: list[SkippedAnnotationSummaryItem]
    created_at: datetime
    completed_at: datetime | None = None


class AnnotationListResponse(BaseModel):
    document_id: uuid.UUID
    total: int
    items: list[FindingAnnotationResponse]


class AnnotationsByModuleResponse(BaseModel):
    document_id: uuid.UUID
    artifact_id: uuid.UUID
    total: int
    modules: dict[str, list[FindingAnnotationResponse]]
