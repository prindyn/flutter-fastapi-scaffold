"""Anonymous feedback / bug-report endpoint.

No auth required, rate-limited per client IP (resolved via the trusted-proxy
helper so the limit can't be bypassed by spoofing ``X-Forwarded-For``). This is
a worked example of the client-IP + rate-limiter utilities; swap the "log it"
body for your own sink (DB row, Slack webhook, issue tracker…).
"""

import uuid

import structlog
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.observability.client_ip import get_client_ip
from app.observability.rate_limit import SlidingWindowLimiter, rate_limit_headers
from app.services.pii_redactor import redact_pii

logger = structlog.get_logger()

router = APIRouter()

# 5 submissions per IP per 10 minutes (in-memory; see rate_limit.py for the
# multi-instance caveat).
_limiter = SlidingWindowLimiter(max_requests=5, window_seconds=600)


class FeedbackRequest(BaseModel):
    """Anonymous feedback payload."""

    category: str = Field(default="other", max_length=64)
    message: str = Field(min_length=1, max_length=4000)
    context: dict = Field(default_factory=dict)


class FeedbackResponse(BaseModel):
    id: str
    status: str = "received"


@router.post("/", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback(request: Request, payload: FeedbackRequest) -> FeedbackResponse:
    client_ip = get_client_ip(request)
    decision = _limiter.check(client_ip)
    if not decision.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many submissions. Please try again later.",
            headers=rate_limit_headers(decision),
        )

    feedback_id = uuid.uuid4().hex
    # Free-text from an anonymous, unauthenticated caller — strip incidental PII
    # (emails / phones / cards) before it reaches the logs or an error tracker.
    logger.info(
        "feedback_received",
        feedback_id=feedback_id,
        category=payload.category,
        message=redact_pii(payload.message),
        context=payload.context,
    )
    # TODO: persist to your sink of choice (DB, Slack, issue tracker).
    return FeedbackResponse(id=feedback_id)
