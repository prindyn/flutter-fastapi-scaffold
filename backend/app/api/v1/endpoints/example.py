"""
Example endpoint - Replace with your actual endpoints.
"""

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = structlog.get_logger()

router = APIRouter()


class ExampleRequest(BaseModel):
    """Example request model."""

    message: str


class ExampleResponse(BaseModel):
    """Example response model."""

    status: str
    message: str
    echo: str


@router.post("/", response_model=ExampleResponse)
async def example_endpoint(request: ExampleRequest) -> ExampleResponse:
    """
    Example endpoint that echoes the input.

    Replace this with your actual business logic.
    """
    logger.info("example_request", message=request.message)

    if not request.message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    return ExampleResponse(
        status="success",
        message="Example endpoint working",
        echo=request.message,
    )


@router.get("/ping")
async def ping():
    """Simple ping endpoint for testing."""
    return {"ping": "pong"}
