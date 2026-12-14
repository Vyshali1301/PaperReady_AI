"""Add PDF extraction and anchor location fields

Revision ID: 20261210_0007
Revises: 20261210_0006
Create Date: 2026-12-10 21:30:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261210_0007"
down_revision: Union[str, None] = "20261210_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("research_documents", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column(
        "research_documents",
        sa.Column("is_scanned", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("document_location_anchors", sa.Column("page_number", sa.Integer(), nullable=True))
    op.add_column("document_location_anchors", sa.Column("block_index", sa.Integer(), nullable=True))
    op.add_column("document_location_anchors", sa.Column("bbox", sa.JSON(), nullable=True))
    op.create_index("ix_doc_anchors_page_number", "document_location_anchors", ["page_number"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_doc_anchors_page_number", table_name="document_location_anchors")
    op.drop_column("document_location_anchors", "bbox")
    op.drop_column("document_location_anchors", "block_index")
    op.drop_column("document_location_anchors", "page_number")
    op.drop_column("research_documents", "is_scanned")
    op.drop_column("research_documents", "page_count")
