"""
Billing / entitlements endpoints.

  POST /billing/webhook/revenuecat  - receive purchase-provider webhooks
  GET  /billing/entitlements/me     - the caller's entitlement (server truth)

The webhook is the only writer of entitlement state. The client reads
``/entitlements/me`` to gate premium content and never writes here.
"""

import structlog
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.api.v1.dependencies import require_auth
from app.schemas.billing import EntitlementResponse, WebhookResponse
from app.services.auth import AuthUser
from app.services.purchases import (
    PurchaseAuthError,
    get_entitlement_store,
    get_purchase_provider,
)

logger = structlog.get_logger()

router = APIRouter()


@router.post("/webhook/revenuecat", response_model=WebhookResponse)
async def revenuecat_webhook(
    request: Request,
    authorization: str | None = Header(default=None),
) -> WebhookResponse:
    """Ingest a RevenueCat webhook and update the stored entitlement."""
    provider = get_purchase_provider()
    if provider is None or provider.name != "revenuecat":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not enabled")

    try:
        provider.verify_webhook_auth(authorization)
    except PurchaseAuthError as exc:
        logger.warning("webhook_unauthorized", provider=provider.name)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.message) from exc

    try:
        payload = await request.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON body"
        ) from exc

    event = provider.parse_webhook(payload)
    if event is None:
        return WebhookResponse(status="ignored")

    # Optionally re-verify against the provider's REST source of truth before
    # persisting (no-op unless REVENUECAT_VALIDATE_VIA_REST is enabled). Runs in
    # a threadpool because the REST client is synchronous.
    reconcile = getattr(provider, "reconcile_event", None)
    if reconcile is not None:
        event = await run_in_threadpool(reconcile, event)

    store = get_entitlement_store()
    _, applied = await run_in_threadpool(store.apply_event, event)
    logger.info(
        "webhook_processed",
        provider=provider.name,
        event_id=event.event_id,
        type=event.type,
        applied=applied,
    )
    return WebhookResponse(
        status="processed" if applied else "duplicate",
        event_id=event.event_id,
        applied=applied,
    )


@router.get("/entitlements/me", response_model=EntitlementResponse)
async def get_my_entitlement(
    entitlement_id: str = "pro",
    user: AuthUser = Depends(require_auth),
) -> EntitlementResponse:
    """Return the authenticated user's entitlement - the source of truth."""
    store = get_entitlement_store()
    entitlement = await run_in_threadpool(store.get_entitlement, user.id, entitlement_id)
    return EntitlementResponse.from_entitlement(entitlement)
