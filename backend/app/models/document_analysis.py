import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AnalysisStatus(str, enum.Enum):
    """Lifecycle status of a Phase 3 research-paper analysis run."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class DocumentAnalysis(Base):
    """Persistent Phase 3 analysis results linked to an uploaded ResearchDocument."""

    __tablename__ = "document_analyses"
    __table_args__ = (
        Index("ix_document_analyses_document_id", "document_id"),
        Index("ix_document_analyses_status", "status"),
        Index("ix_document_analyses_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    analysis_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AnalysisStatus.PENDING.value,
    )

    structure_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    section_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    figures_tables_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    cross_reference_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    citations_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    references_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    writing_risk_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    findings: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )
