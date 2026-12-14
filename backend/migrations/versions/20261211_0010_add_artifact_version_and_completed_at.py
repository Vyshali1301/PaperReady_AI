"""Add version_number and completed_at to generated_artifacts for unified artifact lifecycle.

Revision ID: 20261211_0010
Revises: 20261211_0009
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261211_0010"
down_revision: Union[str, Sequence[str], None] = "20261211_0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "generated_artifacts",
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "generated_artifacts",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_generated_artifacts_doc_type_version",
        "generated_artifacts",
        ["document_id", "artifact_type", "version_number"],
    )


def downgrade() -> None:
    op.drop_index("ix_generated_artifacts_doc_type_version", table_name="generated_artifacts")
    op.drop_column("generated_artifacts", "completed_at")
    op.drop_column("generated_artifacts", "version_number")
