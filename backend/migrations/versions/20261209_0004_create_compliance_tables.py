"""Create compliance and readiness tables

Revision ID: 20261209_0004
Revises: 20261208_0003
Create Date: 2026-12-09 12:50:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261209_0004"
down_revision: Union[str, None] = "20261208_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "compliance_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_analysis_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conference_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("requirement_snapshot_count", sa.Integer(), nullable=False),
        sa.Column("requirement_snapshots", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conference_id"], ["conferences.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_analysis_id"], ["document_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["research_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edition_id"], ["conference_editions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["extraction_run_id"], ["conference_extraction_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_assessments_document_id", "compliance_assessments", ["document_id"], unique=False)
    op.create_index("ix_compliance_assessments_edition_id", "compliance_assessments", ["edition_id"], unique=False)
    op.create_index("ix_compliance_assessments_status", "compliance_assessments", ["status"], unique=False)

    op.create_table(
        "compliance_findings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assessment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conference_requirement_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("rule_id", sa.String(length=128), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("requirement_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("actual_value", sa.JSON(), nullable=True),
        sa.Column("expected_value", sa.JSON(), nullable=True),
        sa.Column("comparison_details", sa.JSON(), nullable=True),
        sa.Column("limitation", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["compliance_assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conference_requirement_id"], ["conference_requirements.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_findings_assessment_id", "compliance_findings", ["assessment_id"], unique=False)
    op.create_index("ix_compliance_findings_status", "compliance_findings", ["status"], unique=False)
    op.create_index("ix_compliance_findings_category", "compliance_findings", ["category"], unique=False)

    op.create_table(
        "assessment_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("finding_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conference_evidence_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("document_analysis_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("evidence_type", sa.String(length=64), nullable=False),
        sa.Column("source_reference", sa.String(length=1024), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conference_evidence_id"], ["conference_evidence.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["document_analysis_id"], ["document_analyses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["finding_id"], ["compliance_findings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assessment_evidence_finding_id", "assessment_evidence", ["finding_id"], unique=False)

    op.create_table(
        "recommendations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assessment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("finding_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("rule_id", sa.String(length=128), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("affected_area", sa.String(length=128), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["compliance_assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["finding_id"], ["compliance_findings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recommendations_assessment_id", "recommendations", ["assessment_id"], unique=False)
    op.create_index("ix_recommendations_priority", "recommendations", ["priority"], unique=False)

    op.create_table(
        "readiness_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assessment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("overall_category", sa.String(length=32), nullable=False),
        sa.Column("total_applicable", sa.Integer(), nullable=False),
        sa.Column("pass_count", sa.Integer(), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False),
        sa.Column("warning_count", sa.Integer(), nullable=False),
        sa.Column("unknown_count", sa.Integer(), nullable=False),
        sa.Column("not_applicable_count", sa.Integer(), nullable=False),
        sa.Column("critical_issues", sa.JSON(), nullable=True),
        sa.Column("unresolved_requirements", sa.JSON(), nullable=True),
        sa.Column("limitations", sa.JSON(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["compliance_assessments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assessment_id"),
    )


def downgrade() -> None:
    op.drop_table("readiness_assessments")

    op.drop_index("ix_recommendations_priority", table_name="recommendations")
    op.drop_index("ix_recommendations_assessment_id", table_name="recommendations")
    op.drop_table("recommendations")

    op.drop_index("ix_assessment_evidence_finding_id", table_name="assessment_evidence")
    op.drop_table("assessment_evidence")

    op.drop_index("ix_compliance_findings_category", table_name="compliance_findings")
    op.drop_index("ix_compliance_findings_status", table_name="compliance_findings")
    op.drop_index("ix_compliance_findings_assessment_id", table_name="compliance_findings")
    op.drop_table("compliance_findings")

    op.drop_index("ix_compliance_assessments_status", table_name="compliance_assessments")
    op.drop_index("ix_compliance_assessments_edition_id", table_name="compliance_assessments")
    op.drop_index("ix_compliance_assessments_document_id", table_name="compliance_assessments")
    op.drop_table("compliance_assessments")
