from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class FindingSchema(BaseModel):
    """Standardized evidence-based finding emitted by all Phase 3 modules."""

    module_name: str
    finding_id: str
    status: Literal["PASS", "WARNING", "ISSUE", "UNKNOWN"]
    severity: Literal["info", "low", "medium", "high"]
    short_description: str
    detailed_explanation: str
    evidence: list[str] = Field(default_factory=list)
    location: str | None = None
    confidence: Literal["high", "medium", "low", "uncertain"] | None = None
    limitations: str | None = None
    suggested_action: str | None = None


class AnalyzeDocumentRequest(BaseModel):
    """Optional parameters when triggering Phase 3 analysis."""

    verify_external_references: bool = False


class AnalysisStatusResponse(BaseModel):
    """Analysis execution status and timestamps."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    analysis_version: str
    status: str
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentAnalysisResponse(AnalysisStatusResponse):
    """Complete Phase 3 analysis response for a document."""

    structure_result: dict[str, Any] | None = None
    section_result: dict[str, Any] | None = None
    figures_tables_result: dict[str, Any] | None = None
    cross_reference_result: dict[str, Any] | None = None
    citations_result: dict[str, Any] | None = None
    references_result: dict[str, Any] | None = None
    writing_risk_result: dict[str, Any] | None = None
    findings: list[FindingSchema] | None = None


class SectionAnalysisResponse(BaseModel):
    """Module A & B section/structure analysis response."""

    document_id: uuid.UUID
    analysis_id: uuid.UUID
    status: str
    structure_result: dict[str, Any] | None = None
    section_result: dict[str, Any] | None = None
    findings: list[FindingSchema] = Field(default_factory=list)


class FiguresTablesAnalysisResponse(BaseModel):
    """Module C figure & table extraction/analysis response."""

    document_id: uuid.UUID
    analysis_id: uuid.UUID
    status: str
    figures_tables_result: dict[str, Any] | None = None
    findings: list[FindingSchema] = Field(default_factory=list)


class CrossReferencesAnalysisResponse(BaseModel):
    """Module D cross-reference verification response."""

    document_id: uuid.UUID
    analysis_id: uuid.UUID
    status: str
    cross_reference_result: dict[str, Any] | None = None
    findings: list[FindingSchema] = Field(default_factory=list)


class CitationsAnalysisResponse(BaseModel):
    """Module E & F citation and reference verification response."""

    document_id: uuid.UUID
    analysis_id: uuid.UUID
    status: str
    citations_result: dict[str, Any] | None = None
    references_result: dict[str, Any] | None = None
    findings: list[FindingSchema] = Field(default_factory=list)


class WritingRiskAnalysisResponse(BaseModel):
    """Module G writing-risk indicators response."""

    document_id: uuid.UUID
    analysis_id: uuid.UUID
    status: str
    writing_risk_result: dict[str, Any] | None = None
    findings: list[FindingSchema] = Field(default_factory=list)
