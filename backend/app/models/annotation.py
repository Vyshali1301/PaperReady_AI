import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class AnnotationStatus(str, enum.Enum):
    """Outcome status of attempting to apply an annotation to a generated artifact."""

    APPLIED = "APPLIED"
    SKIPPED_UNANCHORED = "SKIPPED_UNANCHORED"
    SKIPPED_AMBIGUOUS = "SKIPPED_AMBIGUOUS"
    SKIPPED_OVERLAP = "SKIPPED_OVERLAP"
    SKIPPED_UNSUPPORTED = "SKIPPED_UNSUPPORTED"
    FAILED = "FAILED"


class ArtifactType(str, enum.Enum):
    """Supported generated artifact formats."""

    ANNOTATED_DOCX = "ANNOTATED_DOCX"
    ANNOTATED_PDF = "ANNOTATED_PDF"


class ArtifactStatus(str, enum.Enum):
    """Lifecycle status of an artifact generation job."""

    PENDING = "PENDING"
    GENERATING = "GENERATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


VALID_ARTIFACT_TRANSITIONS: dict[str, set[str]] = {
    ArtifactStatus.PENDING.value: {ArtifactStatus.GENERATING.value, ArtifactStatus.FAILED.value},
    ArtifactStatus.GENERATING.value: {ArtifactStatus.COMPLETED.value, ArtifactStatus.FAILED.value},
    ArtifactStatus.COMPLETED.value: set(),
    ArtifactStatus.FAILED.value: set(),
}


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class GeneratedArtifact(Base):
    """Metadata for a generated reviewed manuscript artifact stored in processed/."""

    __tablename__ = "generated_artifacts"
    __table_args__ = (
        Index("ix_generated_artifacts_document_id", "document_id"),
        Index("ix_generated_artifacts_status", "status"),
        Index("ix_generated_artifacts_doc_type_version", "document_id", "artifact_type", "version_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    compliance_assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="SET NULL"),
        nullable=True,
    )
    artifact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=ArtifactStatus.PENDING.value)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    download_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    applied_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    annotations: Mapped[list["FindingAnnotation"]] = relationship(
        back_populates="artifact",
        cascade="all, delete-orphan",
    )


class FindingAnnotation(Base):
    """Per-finding annotation record linking a DocumentLocationAnchor to a reviewed artifact."""

    __tablename__ = "finding_annotations"
    __table_args__ = (
        Index("ix_finding_annotations_document_id", "document_id"),
        Index("ix_finding_annotations_artifact_id", "artifact_id"),
        Index("ix_finding_annotations_finding_id", "finding_id"),
        Index("ix_finding_annotations_status", "annotation_status"),
        Index("ix_finding_annotations_page_number", "page_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generated_artifacts.id", ondelete="CASCADE"),
        nullable=True,
    )
    anchor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_location_anchors.id", ondelete="SET NULL"),
        nullable=True,
    )
    finding_id: Mapped[str] = mapped_column(String(128), nullable=False)
    analysis_module: Mapped[str] = mapped_column(String(64), nullable=False)
    annotation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    annotation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    exact_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    comment_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    highlight_color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    match_method: Mapped[str] = mapped_column(String(32), nullable=False, default="UNANCHORED")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    artifact: Mapped["GeneratedArtifact | None"] = relationship(back_populates="annotations")
