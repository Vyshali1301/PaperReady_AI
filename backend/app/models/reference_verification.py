from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ReferenceVerification(Base):
    """Persisted multi-source scholarly verification record for a single manuscript reference."""

    __tablename__ = "reference_verifications"
    __table_args__ = (
        Index("ix_ref_verifications_document_id", "document_id"),
        Index("ix_ref_verifications_analysis_id", "document_analysis_id"),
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

    ref_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ref_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_authors: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_year: Mapped[str | None] = mapped_column(String(32), nullable=True)
    extracted_doi: Mapped[str | None] = mapped_column(String(255), nullable=True)

    verification_status: Mapped[str] = mapped_column(String(48), nullable=False)
    matched_record: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    mismatched_fields: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    source_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    doi_resolves: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    providers_checked: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    is_cached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
