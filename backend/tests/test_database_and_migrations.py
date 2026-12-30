from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest

from app.database.session import check_database_connection
from app.models import (
    Base,
    ExtractionStatus,
    ProcessingStatus,
    ResearchDocument,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_research_document_model_is_registered_on_metadata() -> None:
    assert "research_documents" in Base.metadata.tables
    assert "document_analyses" in Base.metadata.tables
    for tbl in (
        "conferences",
        "conference_editions",
        "conference_sources",
        "conference_extraction_runs",
        "conference_requirements",
        "conference_evidence",
        "compliance_assessments",
        "compliance_findings",
        "assessment_evidence",
        "recommendations",
        "readiness_assessments",
        "document_location_anchors",
        "generated_artifacts",
        "finding_annotations",
    ):
        assert tbl in Base.metadata.tables
    doc = ResearchDocument(
        original_filename="paper.docx",
        stored_filename="uuid.docx",
        file_extension=".docx",
        file_size=1234,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        file_hash="a" * 64,
        processing_status=ProcessingStatus.UPLOADED.value,
        extraction_status=ExtractionStatus.PENDING.value,
    )
    assert doc.processing_status == "UPLOADED"
    assert doc.extraction_status == "PENDING"


def test_alembic_initial_migration_loads_and_has_single_head() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["20261228_0011"]


def test_postgresql_live_connection_if_available() -> None:
    connected, status_msg = check_database_connection()
    if not connected:
        pytest.skip(f"PostgreSQL server not connected: {status_msg}")
    assert status_msg == "connected"
