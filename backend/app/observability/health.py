"""
Health check endpoint for deployment validation and uptime monitoring.
"""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str = "0.1.0"


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """
    Health check endpoint.

    Used by:
    - Render deployment health checks
    - Grafana synthetic monitoring
    - Load balancer health probes
    """
    return HealthResponse(status="ok")
