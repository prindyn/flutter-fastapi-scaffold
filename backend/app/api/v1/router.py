"""
API v1 Router - Aggregates all endpoint routers.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import example

api_router = APIRouter()

# Include endpoint routers
api_router.include_router(example.router, prefix="/example", tags=["example"])

# Add more routers as needed:
# api_router.include_router(users.router, prefix="/users", tags=["users"])
# api_router.include_router(items.router, prefix="/items", tags=["items"])
