from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict


class DocumentLocationAnchorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    document_analysis_id: uuid.UUID | None = None
    compliance_assessment_id: uuid.UUID | None = None
    finding_id: str
    analysis_module: str
    issue_category: str
    severity: str
    source_format: str
    section_name: str | None = None
    heading_text: str | None = None
    paragraph_index: int | None = None
    page_number: int | None = None
    block_index: int | None = None
    bbox: list[float] | None = None
    table_index: int | None = None
    table_row_index: int | None = None
    table_col_index: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    exact_excerpt: str | None = None
    context_before: str | None = None
    context_after: str | None = None
    matching_method: str
    matching_confidence: float
    explanation: str
    created_at: datetime


class DocumentAnchorListResponse(BaseModel):
    document_id: uuid.UUID
    total: int
    items: list[DocumentLocationAnchorResponse]
