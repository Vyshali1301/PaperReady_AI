"""Add page_number and bbox columns to finding_annotations for PDF annotations.

Revision ID: 20261211_0009
Revises: 20261210_0008
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261211_0009"
down_revision: Union[str, Sequence[str], None] = "20261210_0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("finding_annotations", sa.Column("page_number", sa.Integer(), nullable=True))
    op.add_column("finding_annotations", sa.Column("bbox", sa.JSON(), nullable=True))
    op.create_index("ix_finding_annotations_page_number", "finding_annotations", ["page_number"])


def downgrade() -> None:
    op.drop_index("ix_finding_annotations_page_number", table_name="finding_annotations")
    op.drop_column("finding_annotations", "bbox")
    op.drop_column("finding_annotations", "page_number")
