"""ORM models package.

Domain tables (manuscripts, analysis jobs, findings, conference profiles)
will be defined in Phase 2 and registered with Alembic via Base.metadata.
"""

from app.database.base import Base

__all__ = ["Base"]
