from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class ConferenceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    official_url: str = Field(min_length=8, max_length=1024)
    acronym: str | None = Field(default=None, max_length=64)
    description: str | None = None
    year: int | None = Field(default=None, ge=1950, le=2100)
    edition_label: str = Field(default="", max_length=128)
    location: str | None = Field(default=None, max_length=255)


class ConferenceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    acronym: str | None = Field(default=None, max_length=64)
    official_url: str | None = Field(default=None, min_length=8, max_length=1024)
    description: str | None = None


class ConferenceEditionCreateRequest(BaseModel):
    year: int | None = Field(default=None, ge=1950, le=2100)
    edition_label: str = Field(default="", max_length=128)
    official_url: str = Field(min_length=8, max_length=1024)
    location: str | None = Field(default=None, max_length=255)


class ConferenceEditionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conference_id: uuid.UUID
    year: int | None = None
    edition_label: str
    official_url: str
    location: str | None = None
    requirements_confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    acronym: str | None = None
    official_url: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime
    editions: list[ConferenceEditionResponse] = Field(default_factory=list)


class ConferenceListResponse(BaseModel):
    items: list[ConferenceResponse]
    total: int
    skip: int
    limit: int


class ConferenceDeleteResponse(BaseModel):
    id: uuid.UUID
    deleted: bool
    message: str


class ConferenceExtractRequest(BaseModel):
    refresh: bool = False
    additional_urls: list[str] = Field(default_factory=list)


class ConferenceSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    edition_id: uuid.UUID
    url: str
    page_type: str
    page_title: str | None = None
    last_fetched_at: datetime | None = None
    http_status: int | None = None
    fetch_status: str
    error_message: str | None = None


class ConferenceEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    requirement_id: uuid.UUID
    source_id: uuid.UUID | None = None
    source_url: str
    source_page_title: str | None = None
    retrieved_at: datetime
    supporting_excerpt: str
    extraction_method: str
    notes: str | None = None


class ConferenceRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    edition_id: uuid.UUID
    extraction_run_id: uuid.UUID
    category: str
    requirement_key: str
    raw_text: str
    normalized_value: dict[str, Any] | None = None
    value_fingerprint: str
    unit: str | None = None
    conditions: str | None = None
    verification_status: str
    is_current: bool
    created_at: datetime
    updated_at: datetime
    evidence_items: list[ConferenceEvidenceResponse] = Field(default_factory=list)


class ConferenceExtractionRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    edition_id: uuid.UUID
    run_number: int
    status: str
    is_refresh: bool
    pages_attempted: int
    pages_succeeded: int
    reference_timestamp: datetime
    timezone_assumptions: dict[str, Any]
    changes_summary: dict[str, Any] | None = None
    limitations: list[str] | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConferenceSummaryResponse(BaseModel):
    conference: dict[str, Any]
    edition: dict[str, Any]
    formatting_standard: dict[str, Any] | None = None
    latest_extraction: dict[str, Any] | None = None
    important_dates: list[dict[str, Any]]
    formatting_rules: list[dict[str, Any]]
    submission_instructions: list[dict[str, Any]]
    expired_items: list[dict[str, Any]]
    uncertain_or_conflicting: list[dict[str, Any]]
    sources: list[dict[str, Any]]


class ConferenceAnalyzeUrlRequest(BaseModel):
    official_url: str = Field(min_length=8, max_length=1024)
    name: str | None = Field(default=None, max_length=255)
    acronym: str | None = Field(default=None, max_length=64)
    year: int | None = Field(default=None, ge=1950, le=2100)
    edition_label: str = Field(default="", max_length=128)
    additional_urls: list[str] = Field(default_factory=list)


class ConferenceAnalyzeUrlResponse(BaseModel):
    conference: ConferenceResponse
    edition: ConferenceEditionResponse
    extraction_run: ConferenceExtractionRunResponse
    summary: ConferenceSummaryResponse
    website_accessible: bool
    access_error: str | None = None
