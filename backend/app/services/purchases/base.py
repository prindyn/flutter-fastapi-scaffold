"""
Base in-app purchases / entitlements abstraction.

The server is the source of truth for entitlements. Purchase providers
(e.g. RevenueCat) deliver lifecycle webhooks that this layer maps onto a
generic ``Entitlement`` record, which is persisted by an ``EntitlementStore``.
Application code gates access by reading the stored entitlement - never by
trusting the client SDK alone.

Configure via environment variables:
    IAP_PROVIDER   revenuecat | none   (default: none)
    IAP_STORE      memory | sqlalchemy (default: memory)
"""

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class EntitlementState(str, Enum):
    """Lifecycle state of a user's entitlement, normalized across stores."""

    ACTIVE = "active"
    """Paid and currently entitled (covers trials)."""

    IN_GRACE_PERIOD = "in_grace_period"
    """Billing failed but the store is retrying; access should be kept."""

    BILLING_RETRY = "billing_retry"
    """Billing failed without a grace period; access policy is up to the app."""

    EXPIRED = "expired"
    """Subscription lapsed; access should be removed."""

    REVOKED = "revoked"
    """Refunded or revoked; access should be removed immediately."""

    NONE = "none"
    """No entitlement on record (default for unknown users)."""

    @property
    def grants_access(self) -> bool:
        """Whether this state should unlock entitled content."""
        return self in (EntitlementState.ACTIVE, EntitlementState.IN_GRACE_PERIOD)


@dataclass
class Entitlement:
    """A user's current entitlement - the server-side source of truth."""

    user_id: str
    entitlement_id: str = "pro"
    state: EntitlementState = EntitlementState.NONE
    product_id: str | None = None
    store: str | None = None  # app_store | play_store | stripe | promotional
    will_renew: bool = False
    expires_at: datetime | None = None
    latest_event_id: str | None = None
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def is_active(self) -> bool:
        """True when the entitlement currently grants access.

        Also defends against a missed/lost ``EXPIRATION`` webhook: provider
        delivery is at-least-once but not guaranteed, so the stored ``state``
        can stay ``ACTIVE`` past the real expiry. A past ``expires_at`` is
        therefore treated as lapsed even when the state still looks active.

        Grace period is exempt: during a billing retry ``expires_at`` is already
        in the past by design, and access should be kept until the store
        resolves or expires it explicitly.
        """
        if not self.state.grants_access:
            return False
        if (
            self.expires_at is not None
            and self.state is not EntitlementState.IN_GRACE_PERIOD
            and self.expires_at < datetime.now(UTC)
        ):
            return False
        return True


@dataclass
class WebhookEvent:
    """A purchase-provider webhook normalized to the fields this layer needs."""

    event_id: str
    """Provider-unique id; used for idempotent processing."""

    type: str
    """Raw provider event type, e.g. ``INITIAL_PURCHASE``."""

    state: EntitlementState
    """Entitlement state this event maps to."""

    user_ids: list[str]
    """All candidate ids for the subscriber (app_user_id, original, aliases).

    The store resolves these to a single canonical user. Searching every id
    is required to survive anonymous-to-identified aliasing.
    """

    entitlement_id: str = "pro"
    product_id: str | None = None
    store: str | None = None
    will_renew: bool = False
    expires_at: datetime | None = None
    event_timestamp_ms: int | None = None


class PurchaseProvider(ABC):
    """A purchase platform that authenticates and parses webhooks."""

    name: str = "unknown"

    @abstractmethod
    def verify_webhook_auth(self, authorization_header: str | None) -> None:
        """Verify the inbound webhook is authentic.

        Raises:
            PurchaseAuthError: if the request cannot be trusted.
        """

    @abstractmethod
    def parse_webhook(self, payload: dict) -> WebhookEvent | None:
        """Normalize a raw webhook body into a ``WebhookEvent``.

        Returns ``None`` for events that carry no entitlement change.
        """


class EntitlementStore(ABC):
    """Persistence for entitlements + processed-event bookkeeping."""

    @abstractmethod
    def get_entitlement(self, user_id: str, entitlement_id: str = "pro") -> Entitlement:
        """Return the user's entitlement, or a ``NONE`` entitlement if absent."""

    @abstractmethod
    def apply_event(self, event: WebhookEvent) -> tuple[Entitlement, bool]:
        """Persist an event idempotently.

        Resolves ``event.user_ids`` to a canonical user, drops duplicate and
        out-of-order events, and upserts the entitlement.

        Returns ``(entitlement, applied)`` where ``applied`` is ``False`` for
        duplicates / stale events.
        """

    @abstractmethod
    def link_user_ids(self, user_ids: list[str]) -> None:
        """Record that all of ``user_ids`` refer to the same subscriber."""


class PurchaseError(Exception):
    """Base error for the purchases layer."""

    def __init__(self, message: str, code: str = "purchase_error"):
        self.message = message
        self.code = code
        super().__init__(message)


class PurchaseAuthError(PurchaseError):
    """Webhook authentication failed."""

    def __init__(self, message: str = "Webhook authentication failed"):
        super().__init__(message, code="webhook_unauthorized")


def get_purchase_provider() -> PurchaseProvider | None:
    """Return the configured purchase provider, or ``None`` if disabled."""
    provider_name = os.getenv("IAP_PROVIDER", "none").lower()

    if provider_name in ("none", ""):
        return None

    if provider_name == "revenuecat":
        from app.services.purchases.revenuecat import RevenueCatProvider

        return RevenueCatProvider()

    raise ValueError(f"Unknown IAP provider: {provider_name}")


_memory_store: EntitlementStore | None = None


def get_entitlement_store() -> EntitlementStore:
    """Return the configured entitlement store.

    ``memory`` (default) is a process-local store - perfect for getting
    started and for tests, but not durable. Switch to ``sqlalchemy`` (backed
    by ``DATABASE_URL``) for production.
    """
    store_name = os.getenv("IAP_STORE", "memory").lower()

    if store_name == "memory":
        global _memory_store
        if _memory_store is None:
            from app.services.purchases.store import InMemoryEntitlementStore

            _memory_store = InMemoryEntitlementStore()
        return _memory_store

    if store_name == "sqlalchemy":
        from app.services.purchases.store import SqlAlchemyEntitlementStore

        return SqlAlchemyEntitlementStore()

    raise ValueError(f"Unknown IAP store: {store_name}")
