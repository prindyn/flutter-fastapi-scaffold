"""
Pydantic schemas for the billing / entitlements API.
"""

from datetime import datetime

from pydantic import BaseModel

from app.services.purchases import Entitlement


class EntitlementResponse(BaseModel):
    """A user's entitlement as exposed to the client (server source of truth)."""

    entitlement_id: str
    state: str
    is_active: bool
    product_id: str | None = None
    store: str | None = None
    will_renew: bool = False
    expires_at: datetime | None = None
    updated_at: datetime | None = None

    @classmethod
    def from_entitlement(cls, entitlement: Entitlement) -> "EntitlementResponse":
        return cls(
            entitlement_id=entitlement.entitlement_id,
            state=entitlement.state.value,
            is_active=entitlement.is_active,
            product_id=entitlement.product_id,
            store=entitlement.store,
            will_renew=entitlement.will_renew,
            expires_at=entitlement.expires_at,
            updated_at=entitlement.updated_at,
        )


class WebhookResponse(BaseModel):
    """Acknowledgement returned to the purchase provider."""

    status: str
    event_id: str | None = None
    applied: bool = False
