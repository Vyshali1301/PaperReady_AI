"""ORM models package.

All SQLAlchemy models must be imported here so Alembic's target_metadata
discovers them automatically.
"""

from app.database.base import Base
from app.models.research_document import (
    ExtractionStatus,
    ProcessingStatus,
    ResearchDocument,
)

__all__ = [
    "Base",
    "ExtractionStatus",
    "ProcessingStatus",
    "ResearchDocument",
]
