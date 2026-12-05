from datetime import datetime, timezone

from app.core.config import settings
from app.database.session import check_database_connection
from app.modules import PLANNED_MODULES
from app.schemas.health import HealthResponse
from app.schemas.system import ModuleSummary, SystemStatusResponse


def get_health_status() -> HealthResponse:
    """Return service health status and real PostgreSQL connectivity state."""
    _connected, db_status = check_database_connection()
    return HealthResponse(
        status="ok",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        timestamp=datetime.now(timezone.utc),
        database=db_status,
    )


def get_system_status() -> SystemStatusResponse:
    """Return Phase 1 system status, database state, and planned module metadata."""
    connected, db_status = check_database_connection()
    return SystemStatusResponse(
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
        phase="Phase 1: Project Foundation & Architecture",
        database_engine="postgresql",
        database_connected=connected,
        database_status=db_status,
        modules=[ModuleSummary(**module) for module in PLANNED_MODULES],
    )
