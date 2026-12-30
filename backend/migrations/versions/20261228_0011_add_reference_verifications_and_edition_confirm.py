"""Add reference_verifications table and requirements_confirmed_at on conference_editions."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261228_0011"
down_revision: Union[str, Sequence[str], None] = "20261211_0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "conference_editions",
        sa.Column("requirements_confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "reference_verifications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "document_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("research_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_analysis_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("document_analyses.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("ref_id", sa.String(length=64), nullable=False),
        sa.Column("ref_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("extracted_title", sa.Text(), nullable=True),
        sa.Column("extracted_authors", sa.Text(), nullable=True),
        sa.Column("extracted_year", sa.String(length=32), nullable=True),
        sa.Column("extracted_doi", sa.String(length=255), nullable=True),
        sa.Column("verification_status", sa.String(length=48), nullable=False),
        sa.Column("matched_record", sa.JSON(), nullable=True),
        sa.Column("mismatched_fields", sa.JSON(), nullable=True),
        sa.Column("source_provider", sa.String(length=64), nullable=True),
        sa.Column("source_url", sa.String(length=1024), nullable=True),
        sa.Column("doi_resolves", sa.Boolean(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("providers_checked", sa.JSON(), nullable=True),
        sa.Column("is_cached", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ref_verifications_document_id", "reference_verifications", ["document_id"])
    op.create_index("ix_ref_verifications_analysis_id", "reference_verifications", ["document_analysis_id"])


def downgrade() -> None:
    op.drop_index("ix_ref_verifications_analysis_id", table_name="reference_verifications")
    op.drop_index("ix_ref_verifications_document_id", table_name="reference_verifications")
    op.drop_table("reference_verifications")
    op.drop_column("conference_editions", "requirements_confirmed_at")
