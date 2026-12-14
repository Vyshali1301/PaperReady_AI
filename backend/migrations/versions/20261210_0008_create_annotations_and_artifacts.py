"""Create generated_artifacts and finding_annotations tables

Revision ID: 20261210_0008
Revises: 20261210_0007
Create Date: 2026-12-10 22:20:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261210_0008"
down_revision: Union[str, None] = "20261210_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "generated_artifacts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_analysis_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("compliance_assessment_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("artifact_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("download_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("file_hash", sa.String(length=64), nullable=True),
        sa.Column("applied_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["compliance_assessment_id"], ["compliance_assessments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["document_analysis_id"], ["document_analyses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["document_id"], ["research_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index("ix_generated_artifacts_document_id", "generated_artifacts", ["document_id"], unique=False)
    op.create_index("ix_generated_artifacts_status", "generated_artifacts", ["status"], unique=False)

    op.create_table(
        "finding_annotations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("artifact_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("anchor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("finding_id", sa.String(length=128), nullable=False),
        sa.Column("analysis_module", sa.String(length=64), nullable=False),
        sa.Column("annotation_type", sa.String(length=32), nullable=False),
        sa.Column("annotation_status", sa.String(length=32), nullable=False),
        sa.Column("exact_excerpt", sa.Text(), nullable=True),
        sa.Column("comment_text", sa.Text(), nullable=True),
        sa.Column("highlight_color", sa.String(length=32), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("match_method", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["anchor_id"], ["document_location_anchors.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["artifact_id"], ["generated_artifacts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["research_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finding_annotations_document_id", "finding_annotations", ["document_id"], unique=False)
    op.create_index("ix_finding_annotations_artifact_id", "finding_annotations", ["artifact_id"], unique=False)
    op.create_index("ix_finding_annotations_finding_id", "finding_annotations", ["finding_id"], unique=False)
    op.create_index("ix_finding_annotations_status", "finding_annotations", ["annotation_status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_finding_annotations_status", table_name="finding_annotations")
    op.drop_index("ix_finding_annotations_finding_id", table_name="finding_annotations")
    op.drop_index("ix_finding_annotations_artifact_id", table_name="finding_annotations")
    op.drop_index("ix_finding_annotations_document_id", table_name="finding_annotations")
    op.drop_table("finding_annotations")

    op.drop_index("ix_generated_artifacts_status", table_name="generated_artifacts")
    op.drop_index("ix_generated_artifacts_document_id", table_name="generated_artifacts")
    op.drop_table("generated_artifacts")
