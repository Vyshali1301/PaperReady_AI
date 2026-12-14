from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict


class DocumentSummaryResponse(BaseModel):
    """Metadata and status representation of a ResearchDocument (excludes extracted text and paths)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    file_extension: str
    file_size: int
    content_type: str
    file_hash: str
    upload_timestamp: datetime
    processing_status: str
    extraction_status: str
    page_count: int | None = None
    is_scanned: bool = False
    document_metadata: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    """Paginated list of uploaded research documents."""

    items: list[DocumentSummaryResponse]
    total: int
    skip: int
    limit: int


class DocumentContentResponse(BaseModel):
    """Extracted text, structural counts, warnings, and limitations for a document."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    processing_status: str
    extraction_status: str
    page_count: int | None = None
    is_scanned: bool = False
    document_metadata: dict[str, Any] | None = None
    extracted_content: dict[str, Any] | None = None
    error_message: str | None = None


class DocumentDeleteResponse(BaseModel):
    """Response returned after deleting a document and its stored file."""

    id: uuid.UUID
    deleted: bool
    message: str


class DocumentPagesResponse(BaseModel):
    """Page-level extracted text, blocks, bounding boxes, and scanned flags."""

    document_id: uuid.UUID
    file_extension: str
    extraction_status: str
    page_count: int | None = None
    is_scanned: bool = False
    ocr_available: bool = False
    scanned_pages: list[int] = []
    pages: list[dict[str, Any]] = []
