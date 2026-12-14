import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AnchorMatchMethod(str, enum.Enum):
    """Deterministic method used to anchor a finding to manuscript content."""

    EXACT = "EXACT"
    FUZZY = "FUZZY"
    SECTION_ONLY = "SECTION_ONLY"
    UNANCHORED = "UNANCHORED"


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class DocumentLocationAnchor(Base):
    """Stable location anchor connecting a research/compliance finding to manuscript text."""

    __tablename__ = "document_location_anchors"
    __table_args__ = (
        Index("ix_doc_anchors_document_id", "document_id"),
        Index("ix_doc_anchors_finding_id", "finding_id"),
        Index("ix_doc_anchors_analysis_id", "document_analysis_id"),
        Index("ix_doc_anchors_assessment_id", "compliance_assessment_id"),
        Index("ix_doc_anchors_page_number", "page_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_analyses.id", ondelete="CASCADE"),
        nullable=True,
    )
    compliance_assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
        nullable=True,
    )

    finding_id: Mapped[str] = mapped_column(String(128), nullable=False)
    analysis_module: Mapped[str] = mapped_column(String(64), nullable=False)
    issue_category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    source_format: Mapped[str] = mapped_column(String(16), nullable=False, default="docx")

    section_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    heading_text: Mapped[str | None] = mapped_column(String(512), nullable=True)
    paragraph_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    block_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    table_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    table_row_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    table_col_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)

    exact_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_before: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_after: Mapped[str | None] = mapped_column(Text, nullable=True)
    matching_method: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AnchorMatchMethod.UNANCHORED.value,
    )
    matching_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
