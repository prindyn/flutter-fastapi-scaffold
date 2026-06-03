"""Global FastAPI exception handlers — keep error responses sanitized.

1. ``HTTPException`` keeps its caller-chosen status + detail (FastAPI default).
2. Anything else (truly uncaught) becomes a generic 500 with a stable shape
   ``{"detail": "Internal server error", "request_id": "..."}`` while the full
   exception is logged with ``exc_info`` so engineers can debug from logs
   without the client ever seeing internals.

The request id is also placed in the ``X-Request-Id`` response header so clients
can quote it when reporting issues.
"""

from __future__ import annotations

import uuid

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse

from app.services.errors import SafeUserError

log = structlog.get_logger(__name__)


async def _safe_user_error_handler(request: Request, exc: SafeUserError) -> JSONResponse:
    """Surface a SafeUserError's message verbatim as a 400 (its message is, by
    contract, written for end users)."""
    return JSONResponse(status_code=400, content={"detail": str(exc)})


async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = uuid.uuid4().hex
    log.error(
        "unhandled_exception",
        exc_info=exc,
        request_id=request_id,
        path=request.url.path,
        method=request.method,
        error_type=type(exc).__name__,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
        headers={"X-Request-Id": request_id},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach the project-wide exception handlers to ``app``."""
    # Preserve FastAPI's default HTTPException behaviour explicitly so future
    # additions to the catch-all can't accidentally swallow it.
    app.add_exception_handler(HTTPException, http_exception_handler)
    # SafeUserError carries a client-safe message → clean 400 (registered before
    # the catch-all so it isn't swallowed into a generic 500).
    app.add_exception_handler(SafeUserError, _safe_user_error_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
