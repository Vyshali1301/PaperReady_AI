"""Create document_analyses table

Revision ID: 20261207_0002
Revises: 20261205_0001
Create Date: 2026-12-07 21:30:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261207_0002"
down_revision: Union[str, None] = "20261205_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("analysis_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("structure_result", sa.JSON(), nullable=True),
        sa.Column("section_result", sa.JSON(), nullable=True),
        sa.Column("figures_tables_result", sa.JSON(), nullable=True),
        sa.Column("cross_reference_result", sa.JSON(), nullable=True),
        sa.Column("citations_result", sa.JSON(), nullable=True),
        sa.Column("references_result", sa.JSON(), nullable=True),
        sa.Column("writing_risk_result", sa.JSON(), nullable=True),
        sa.Column("findings", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["research_documents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_document_analyses_document_id",
        "document_analyses",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        "ix_document_analyses_status",
        "document_analyses",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_document_analyses_created_at",
        "document_analyses",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_document_analyses_created_at", table_name="document_analyses")
    op.drop_index("ix_document_analyses_status", table_name="document_analyses")
    op.drop_index("ix_document_analyses_document_id", table_name="document_analyses")
    op.drop_table("document_analyses")
