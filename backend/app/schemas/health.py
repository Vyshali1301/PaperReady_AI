from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Schema for GET /health."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    database: str = Field(
        description="Honest PostgreSQL connectivity state (e.g. 'connected' or 'not_connected')."
    )
