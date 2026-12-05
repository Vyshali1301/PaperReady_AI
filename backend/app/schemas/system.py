from typing import List, Literal

from pydantic import BaseModel


class ModuleSummary(BaseModel):
    """Metadata describing one of the eight planned analysis modules."""

    id: str
    name: str
    package: str
    status: Literal["planned", "in_progress", "implemented"]
    description: str


class SystemStatusResponse(BaseModel):
    """Schema for GET /api/v1/system/status."""

    application: str
    version: str
    phase: str
    database_engine: Literal["postgresql"]
    database_connected: bool
    database_status: str
    modules: List[ModuleSummary]
