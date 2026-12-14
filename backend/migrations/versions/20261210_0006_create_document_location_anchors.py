"""Create document_location_anchors table

Revision ID: 20261210_0006
Revises: 20261209_0005
Create Date: 2026-12-10 18:35:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261210_0006"
down_revision: Union[str, None] = "20261209_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_location_anchors",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_analysis_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("compliance_assessment_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("finding_id", sa.String(length=128), nullable=False),
        sa.Column("analysis_module", sa.String(length=64), nullable=False),
        sa.Column("issue_category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("source_format", sa.String(length=16), nullable=False),
        sa.Column("section_name", sa.String(length=255), nullable=True),
        sa.Column("heading_text", sa.String(length=512), nullable=True),
        sa.Column("paragraph_index", sa.Integer(), nullable=True),
        sa.Column("table_index", sa.Integer(), nullable=True),
        sa.Column("table_row_index", sa.Integer(), nullable=True),
        sa.Column("table_col_index", sa.Integer(), nullable=True),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("exact_excerpt", sa.Text(), nullable=True),
        sa.Column("context_before", sa.Text(), nullable=True),
        sa.Column("context_after", sa.Text(), nullable=True),
        sa.Column("matching_method", sa.String(length=32), nullable=False),
        sa.Column("matching_confidence", sa.Float(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["compliance_assessment_id"], ["compliance_assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_analysis_id"], ["document_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["research_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_doc_anchors_document_id", "document_location_anchors", ["document_id"], unique=False)
    op.create_index("ix_doc_anchors_finding_id", "document_location_anchors", ["finding_id"], unique=False)
    op.create_index("ix_doc_anchors_analysis_id", "document_location_anchors", ["document_analysis_id"], unique=False)
    op.create_index("ix_doc_anchors_assessment_id", "document_location_anchors", ["compliance_assessment_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_doc_anchors_assessment_id", table_name="document_location_anchors")
    op.drop_index("ix_doc_anchors_analysis_id", table_name="document_location_anchors")
    op.drop_index("ix_doc_anchors_finding_id", table_name="document_location_anchors")
    op.drop_index("ix_doc_anchors_document_id", table_name="document_location_anchors")
    op.drop_table("document_location_anchors")
