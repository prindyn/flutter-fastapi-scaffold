"""
In-app purchases / entitlements service.

Server-authoritative entitlement tracking driven by purchase-provider webhooks
(RevenueCat by default). Configure via ``IAP_PROVIDER`` and ``IAP_STORE``.
"""

from app.services.purchases.base import (
    Entitlement,
    EntitlementState,
    EntitlementStore,
    PurchaseAuthError,
    PurchaseError,
    PurchaseProvider,
    WebhookEvent,
    get_entitlement_store,
    get_purchase_provider,
)

__all__ = [
    "Entitlement",
    "EntitlementState",
    "EntitlementStore",
    "PurchaseAuthError",
    "PurchaseError",
    "PurchaseProvider",
    "WebhookEvent",
    "get_entitlement_store",
    "get_purchase_provider",
]
