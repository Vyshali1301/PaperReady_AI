from fastapi import APIRouter

from app.schemas.system import SystemStatusResponse
from app.services.health_service import get_system_status

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/status", response_model=SystemStatusResponse)
def read_system_status() -> SystemStatusResponse:
    """Return current system phase, database connectivity, and planned module registry."""
    return get_system_status()
