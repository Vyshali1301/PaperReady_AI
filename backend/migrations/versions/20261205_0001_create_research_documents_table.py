"""Create research_documents table

Revision ID: 20261205_0001
Revises:
Create Date: 2026-12-05 19:10:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261205_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "research_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_extension", sa.String(length=16), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("upload_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False),
        sa.Column("extraction_status", sa.String(length=32), nullable=False),
        sa.Column("extracted_content", sa.JSON(), nullable=True),
        sa.Column("document_metadata", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_hash"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index("ix_research_documents_file_hash", "research_documents", ["file_hash"], unique=True)
    op.create_index(
        "ix_research_documents_processing_status",
        "research_documents",
        ["processing_status"],
        unique=False,
    )
    op.create_index(
        "ix_research_documents_extraction_status",
        "research_documents",
        ["extraction_status"],
        unique=False,
    )
    op.create_index(
        "ix_research_documents_created_at",
        "research_documents",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_research_documents_created_at", table_name="research_documents")
    op.drop_index("ix_research_documents_extraction_status", table_name="research_documents")
    op.drop_index("ix_research_documents_processing_status", table_name="research_documents")
    op.drop_index("ix_research_documents_file_hash", table_name="research_documents")
    op.drop_table("research_documents")
