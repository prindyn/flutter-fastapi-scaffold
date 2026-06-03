"""
{{DISPLAY_NAME}} - FastAPI Backend

Main application entry point with middleware configuration.
"""

# Configure logging before any imports
from app.observability.logging import configure_logging

configure_logging()

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.error_handlers import register_exception_handlers
from app.api.v1.router import api_router
from app.config import settings
from app.middleware import RequestSizeLimitMiddleware, SecurityHeadersMiddleware
from app.observability.health import router as health_router

# Initialize Sentry if DSN is configured
if settings.sentry_dsn:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.env,
        integrations=[FastApiIntegration()],
        traces_sample_rate=0.1,
        send_default_pii=False,
    )

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Application lifespan handler."""
    logger.info("application_startup", env=settings.env)
    yield
    logger.info("application_shutdown")


app = FastAPI(
    title="{{DISPLAY_NAME}} API",
    description="Backend API for {{DISPLAY_NAME}}",
    version="0.1.0",
    lifespan=lifespan,
)

# Middleware. add_middleware wraps in reverse order, so the security headers
# middleware (added last) is outermost and stamps every response.
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# CSP is opt-in (it only matters for HTML responses): if this app serves any
# HTML, pass e.g. csp="default-src 'self'" here, optionally scoped with
# csp_path_prefixes=(...). A pure JSON API can leave it unset.
app.add_middleware(SecurityHeadersMiddleware, production=settings.is_production)

# OpenTelemetry tracing — OPT-IN. Both calls are no-ops unless
# OTEL_EXPORTER_OTLP_ENDPOINT is set, so this stays inert in dev / when unused.
# (Metrics live in app/observability/metrics.py; create instruments lazily via
# get_meter()/create_request_counter() where you record them.)
if settings.otel_exporter_otlp_endpoint:
    from app.observability.tracing import configure_tracing, instrument_fastapi

    configure_tracing()
    instrument_fastapi(app)

# Global exception handlers: sanitized 500s with a quotable X-Request-Id.
register_exception_handlers(app)

# Include routers
app.include_router(health_router)
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "{{DISPLAY_NAME}} API", "version": "0.1.0"}
