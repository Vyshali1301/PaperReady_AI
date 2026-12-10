"""Add partial unique index for concurrent PROCESSING assessments

Revision ID: 20261209_0005
Revises: 20261209_0004
Create Date: 2026-12-09 18:45:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261209_0005"
down_revision: Union[str, None] = "20261209_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_compliance_assessments_processing",
        "compliance_assessments",
        ["document_id", "edition_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PROCESSING'"),
    )


def downgrade() -> None:
    op.drop_index("uq_compliance_assessments_processing", table_name="compliance_assessments")
