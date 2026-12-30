import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class VerificationStatus(str, enum.Enum):
    """Evidence-backed verification status for extracted conference requirements."""

    VERIFIED = "VERIFIED"
    UNCERTAIN = "UNCERTAIN"
    CONFLICTING = "CONFLICTING"
    UNKNOWN = "UNKNOWN"
    EXPIRED = "EXPIRED"


class ExtractionRunStatus(str, enum.Enum):
    """Lifecycle status of a conference extraction run."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class SourceFetchStatus(str, enum.Enum):
    """Retrieval status of a conference source page."""

    PENDING = "PENDING"
    FETCHED = "FETCHED"
    FAILED = "FAILED"
    UNSUPPORTED = "UNSUPPORTED"


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class Conference(Base):
    """Top-level academic conference profile."""

    __tablename__ = "conferences"
    __table_args__ = (
        Index("ix_conferences_name", "name"),
        Index("ix_conferences_acronym", "acronym"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    acronym: Mapped[str | None] = mapped_column(String(64), nullable=True)
    official_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    canonical_url_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    editions: Mapped[list["ConferenceEdition"]] = relationship(
        back_populates="conference",
        cascade="all, delete-orphan",
    )


class ConferenceEdition(Base):
    """Specific year/edition of a conference (e.g., 2026)."""

    __tablename__ = "conference_editions"
    __table_args__ = (
        UniqueConstraint("conference_id", "year", "edition_label", name="uq_conference_edition_identity"),
        Index("ix_conference_editions_conference_id", "conference_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conferences.id", ondelete="CASCADE"),
        nullable=False,
    )
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    edition_label: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    official_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    requirements_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    conference: Mapped["Conference"] = relationship(back_populates="editions")
    sources: Mapped[list["ConferenceSource"]] = relationship(
        back_populates="edition",
        cascade="all, delete-orphan",
    )
    extraction_runs: Mapped[list["ConferenceExtractionRun"]] = relationship(
        back_populates="edition",
        cascade="all, delete-orphan",
    )
    requirements: Mapped[list["ConferenceRequirement"]] = relationship(
        back_populates="edition",
        cascade="all, delete-orphan",
    )


class ConferenceSource(Base):
    """Official URL/page fetched for a conference edition."""

    __tablename__ = "conference_sources"
    __table_args__ = (
        UniqueConstraint("edition_id", "url", name="uq_conference_source_edition_url"),
        Index("ix_conference_sources_edition_id", "edition_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_editions.id", ondelete="CASCADE"),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    page_type: Mapped[str] = mapped_column(String(64), nullable=False, default="homepage")
    page_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fetch_status: Mapped[str] = mapped_column(String(32), nullable=False, default=SourceFetchStatus.PENDING.value)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    edition: Mapped["ConferenceEdition"] = relationship(back_populates="sources")


class ConferenceExtractionRun(Base):
    """Audit log of an extraction or refresh execution for a conference edition."""

    __tablename__ = "conference_extraction_runs"
    __table_args__ = (
        Index("ix_conference_extraction_runs_edition_id", "edition_id"),
        Index("ix_conference_extraction_runs_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_editions.id", ondelete="CASCADE"),
        nullable=False,
    )
    run_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=ExtractionRunStatus.PENDING.value)
    is_refresh: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pages_attempted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pages_succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    reference_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    timezone_assumptions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    changes_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    limitations: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    edition: Mapped["ConferenceEdition"] = relationship(back_populates="extraction_runs")
    requirements: Mapped[list["ConferenceRequirement"]] = relationship(
        back_populates="extraction_run",
        cascade="all, delete-orphan",
    )


class ConferenceRequirement(Base):
    """Structured conference requirement with fingerprint-based deduplication and history."""

    __tablename__ = "conference_requirements"
    __table_args__ = (
        Index("ix_conference_requirements_edition_id", "edition_id"),
        Index("ix_conference_requirements_category", "category"),
        Index("ix_conference_requirements_status", "verification_status"),
        Index(
            "uq_conf_req_current_value",
            "edition_id",
            "category",
            "requirement_key",
            "value_fingerprint",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_editions.id", ondelete="CASCADE"),
        nullable=False,
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_extraction_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    requirement_key: Mapped[str] = mapped_column(String(128), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    value_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default=VerificationStatus.UNKNOWN.value)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    edition: Mapped["ConferenceEdition"] = relationship(back_populates="requirements")
    extraction_run: Mapped["ConferenceExtractionRun"] = relationship(back_populates="requirements")
    evidence_items: Mapped[list["ConferenceEvidence"]] = relationship(
        back_populates="requirement",
        cascade="all, delete-orphan",
    )


class ConferenceEvidence(Base):
    """Traceable source excerpt supporting a ConferenceRequirement."""

    __tablename__ = "conference_evidence"
    __table_args__ = (
        Index("ix_conference_evidence_requirement_id", "requirement_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_requirements.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_sources.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_page_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    supporting_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    requirement: Mapped["ConferenceRequirement"] = relationship(back_populates="evidence_items")
