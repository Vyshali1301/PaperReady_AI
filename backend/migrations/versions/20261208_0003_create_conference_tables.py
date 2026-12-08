"""Create conference intelligence tables

Revision ID: 20261208_0003
Revises: 20261207_0002
Create Date: 2026-12-08 20:28:00+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261208_0003"
down_revision: Union[str, None] = "20261207_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "conferences",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("acronym", sa.String(length=64), nullable=True),
        sa.Column("official_url", sa.String(length=1024), nullable=False),
        sa.Column("canonical_url_key", sa.String(length=512), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_url_key"),
    )
    op.create_index("ix_conferences_name", "conferences", ["name"], unique=False)
    op.create_index("ix_conferences_acronym", "conferences", ["acronym"], unique=False)

    op.create_table(
        "conference_editions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conference_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("edition_label", sa.String(length=128), nullable=False),
        sa.Column("official_url", sa.String(length=1024), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conference_id"], ["conferences.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conference_id", "year", "edition_label", name="uq_conference_edition_identity"),
    )
    op.create_index("ix_conference_editions_conference_id", "conference_editions", ["conference_id"], unique=False)

    op.create_table(
        "conference_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("page_type", sa.String(length=64), nullable=False),
        sa.Column("page_title", sa.String(length=512), nullable=True),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("fetch_status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["edition_id"], ["conference_editions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("edition_id", "url", name="uq_conference_source_edition_url"),
    )
    op.create_index("ix_conference_sources_edition_id", "conference_sources", ["edition_id"], unique=False)

    op.create_table(
        "conference_extraction_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_refresh", sa.Boolean(), nullable=False),
        sa.Column("pages_attempted", sa.Integer(), nullable=False),
        sa.Column("pages_succeeded", sa.Integer(), nullable=False),
        sa.Column("reference_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone_assumptions", sa.JSON(), nullable=False),
        sa.Column("changes_summary", sa.JSON(), nullable=True),
        sa.Column("limitations", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["edition_id"], ["conference_editions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conference_extraction_runs_edition_id", "conference_extraction_runs", ["edition_id"], unique=False)
    op.create_index("ix_conference_extraction_runs_status", "conference_extraction_runs", ["status"], unique=False)

    op.create_table(
        "conference_requirements",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("requirement_key", sa.String(length=128), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("normalized_value", sa.JSON(), nullable=True),
        sa.Column("value_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("conditions", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["edition_id"], ["conference_editions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["extraction_run_id"], ["conference_extraction_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conference_requirements_edition_id", "conference_requirements", ["edition_id"], unique=False)
    op.create_index("ix_conference_requirements_category", "conference_requirements", ["category"], unique=False)
    op.create_index("ix_conference_requirements_status", "conference_requirements", ["verification_status"], unique=False)
    op.create_index(
        "uq_conf_req_current_value",
        "conference_requirements",
        ["edition_id", "category", "requirement_key", "value_fingerprint"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
    )

    op.create_table(
        "conference_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requirement_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("source_page_title", sa.String(length=512), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("supporting_excerpt", sa.Text(), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["requirement_id"], ["conference_requirements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["conference_sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conference_evidence_requirement_id", "conference_evidence", ["requirement_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_conference_evidence_requirement_id", table_name="conference_evidence")
    op.drop_table("conference_evidence")

    op.drop_index(
        "uq_conf_req_current_value",
        table_name="conference_requirements",
        postgresql_where=sa.text("is_current = true"),
    )
    op.drop_index("ix_conference_requirements_status", table_name="conference_requirements")
    op.drop_index("ix_conference_requirements_category", table_name="conference_requirements")
    op.drop_index("ix_conference_requirements_edition_id", table_name="conference_requirements")
    op.drop_table("conference_requirements")

    op.drop_index("ix_conference_extraction_runs_status", table_name="conference_extraction_runs")
    op.drop_index("ix_conference_extraction_runs_edition_id", table_name="conference_extraction_runs")
    op.drop_table("conference_extraction_runs")

    op.drop_index("ix_conference_sources_edition_id", table_name="conference_sources")
    op.drop_table("conference_sources")

    op.drop_index("ix_conference_editions_conference_id", table_name="conference_editions")
    op.drop_table("conference_editions")

    op.drop_index("ix_conferences_acronym", table_name="conferences")
    op.drop_index("ix_conferences_name", table_name="conferences")
    op.drop_table("conferences")
