import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class AssessmentRunStatus(str, enum.Enum):
    """Lifecycle status of a Phase 5 compliance assessment run."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ComplianceStatus(str, enum.Enum):
    """Deterministic compliance evaluation outcome."""

    PASS = "PASS"
    ISSUE = "ISSUE"
    WARNING = "WARNING"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ReadinessCategory(str, enum.Enum):
    """Transparent categorical publication-readiness outcome."""

    NOT_READY = "NOT_READY"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    READY_WITH_LIMITATIONS = "READY_WITH_LIMITATIONS"
    READY = "READY"


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class ComplianceAssessment(Base):
    """Immutable snapshot of a manuscript-vs-conference compliance evaluation."""

    __tablename__ = "compliance_assessments"
    __table_args__ = (
        Index("ix_compliance_assessments_document_id", "document_id"),
        Index("ix_compliance_assessments_edition_id", "edition_id"),
        Index("ix_compliance_assessments_status", "status"),
        Index(
            "uq_compliance_assessments_processing",
            "document_id",
            "edition_id",
            unique=True,
            postgresql_where=text("status = 'PROCESSING'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    conference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conferences.id", ondelete="CASCADE"),
        nullable=False,
    )
    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_editions.id", ondelete="CASCADE"),
        nullable=False,
    )
    extraction_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_extraction_runs.id", ondelete="SET NULL"),
        nullable=True,
    )

    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=AssessmentRunStatus.PENDING.value)
    requirement_snapshot_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    requirement_snapshots: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    findings: Mapped[list["ComplianceFinding"]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
    )
    recommendations: Mapped[list["Recommendation"]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
    )
    readiness: Mapped["ReadinessAssessment | None"] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
        uselist=False,
    )


class ComplianceFinding(Base):
    """Individual deterministic compliance finding for a requirement or intrinsic check."""

    __tablename__ = "compliance_findings"
    __table_args__ = (
        Index("ix_compliance_findings_assessment_id", "assessment_id"),
        Index("ix_compliance_findings_status", "status"),
        Index("ix_compliance_findings_category", "category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    conference_requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_requirements.id", ondelete="SET NULL"),
        nullable=True,
    )
    rule_id: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    requirement_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    actual_value: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    expected_value: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    comparison_details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    limitation: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    assessment: Mapped["ComplianceAssessment"] = relationship(back_populates="findings")
    evidence_items: Mapped[list["AssessmentEvidence"]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
    )


class AssessmentEvidence(Base):
    """Traceable provenance link connecting a finding to conference and paper sources."""

    __tablename__ = "assessment_evidence"
    __table_args__ = (
        Index("ix_assessment_evidence_finding_id", "finding_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    conference_evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conference_evidence.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(1024), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    finding: Mapped["ComplianceFinding"] = relationship(back_populates="evidence_items")


class Recommendation(Base):
    """Actionable deterministic recommendation derived from a ComplianceFinding."""

    __tablename__ = "recommendations"
    __table_args__ = (
        Index("ix_recommendations_assessment_id", "assessment_id"),
        Index("ix_recommendations_priority", "priority"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_id: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    affected_area: Mapped[str] = mapped_column(String(128), nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    assessment: Mapped["ComplianceAssessment"] = relationship(back_populates="recommendations")


class ReadinessAssessment(Base):
    """Categorical publication-readiness summary for a ComplianceAssessment."""

    __tablename__ = "readiness_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    overall_category: Mapped[str] = mapped_column(String(32), nullable=False)
    total_applicable: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pass_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unknown_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    not_applicable_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    critical_issues: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    unresolved_requirements: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    limitations: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    assessment: Mapped["ComplianceAssessment"] = relationship(back_populates="readiness")
