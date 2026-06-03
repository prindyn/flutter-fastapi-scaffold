"""
API v1 Router - Aggregates all endpoint routers.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import billing, example, feedback

api_router = APIRouter()

# Include endpoint routers
api_router.include_router(example.router, prefix="/example", tags=["example"])

# In-app purchases / entitlements (RevenueCat). Inert unless IAP_PROVIDER is set.
api_router.include_router(billing.router, prefix="/billing", tags=["billing"])

# Anonymous, rate-limited feedback / bug reports.
api_router.include_router(feedback.router, prefix="/feedback", tags=["feedback"])

# Add more routers as needed:
# api_router.include_router(users.router, prefix="/users", tags=["users"])
# api_router.include_router(items.router, prefix="/items", tags=["items"])
