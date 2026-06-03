"""
RevenueCat purchase provider.

RevenueCat has no SDK for the server - it is a pure REST + webhooks
integration, so this provider only needs ``httpx`` (already a core dep).

Security model (per RevenueCat docs):
  * Webhooks are authenticated solely by a shared-secret ``Authorization``
    header configured in the RevenueCat dashboard. There is no HMAC/signature.
    We compare it in constant time and fail closed in production.
  * Delivery is at-least-once; retries reuse the same event ``id``. Idempotency
    is handled by the ``EntitlementStore`` keyed on that id.
  * A webhook may arrive under an anonymous app_user_id even after login, so we
    always surface ``app_user_id``, ``original_app_user_id`` and ``aliases`` for
    the store to resolve.
"""

import os
import secrets
from datetime import UTC, datetime

import httpx
import structlog

from app.services.purchases.base import (
    EntitlementState,
    PurchaseAuthError,
    PurchaseProvider,
    WebhookEvent,
)

logger = structlog.get_logger()

# RevenueCat event type -> (entitlement state, will_renew override or None).
# Unlisted types carry no entitlement change and are ignored.
_EVENT_STATE_MAP: dict[str, tuple[EntitlementState, bool | None]] = {
    "INITIAL_PURCHASE": (EntitlementState.ACTIVE, True),
    "RENEWAL": (EntitlementState.ACTIVE, True),
    "PRODUCT_CHANGE": (EntitlementState.ACTIVE, True),
    "UNCANCELLATION": (EntitlementState.ACTIVE, True),
    "NON_RENEWING_PURCHASE": (EntitlementState.ACTIVE, False),
    "SUBSCRIPTION_EXTENDED": (EntitlementState.ACTIVE, None),
    "CANCELLATION": (EntitlementState.ACTIVE, False),  # active until expiry
    "BILLING_ISSUE": (EntitlementState.IN_GRACE_PERIOD, None),
    "EXPIRATION": (EntitlementState.EXPIRED, False),
    "REFUND": (EntitlementState.REVOKED, False),
    "REVOKE": (EntitlementState.REVOKED, False),
}


def _ms_to_datetime(value: int | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromtimestamp(int(value) / 1000, tz=UTC)


def _parse_iso8601(value: str | None) -> datetime | None:
    """Parse a RevenueCat ISO-8601 timestamp (``...Z``) to an aware datetime."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class RevenueCatProvider(PurchaseProvider):
    """RevenueCat webhooks + optional REST validation."""

    name = "revenuecat"

    def __init__(self) -> None:
        self.webhook_auth = (os.getenv("REVENUECAT_WEBHOOK_AUTH_HEADER") or "").strip()
        self.rest_api_key = (os.getenv("REVENUECAT_REST_API_KEY") or "").strip()
        self.rest_base_url = (
            os.getenv("REVENUECAT_REST_BASE_URL") or "https://api.revenuecat.com"
        ).rstrip("/")
        self.rest_timeout = float(os.getenv("REVENUECAT_REST_TIMEOUT_SECONDS") or "5.0")
        self.entitlement_id = os.getenv("IAP_ENTITLEMENT_ID", "pro")
        self.is_production = os.getenv("ENV", "development").lower() == "production"
        # When true (and a REST key is set), reconcile each webhook against the
        # authoritative subscriber object before persisting. Off by default to
        # keep the webhook path free of an extra network call.
        self.validate_via_rest = (
            os.getenv("REVENUECAT_VALIDATE_VIA_REST", "false").lower() == "true"
        )

    # ------------------------------------------------------------------ auth
    def verify_webhook_auth(self, authorization_header: str | None) -> None:
        """Constant-time compare against the dashboard-configured secret.

        Fails closed in production if no secret is configured, so a
        misconfigured deployment can never accept unauthenticated webhooks.
        """
        if not self.webhook_auth:
            if self.is_production:
                raise PurchaseAuthError(
                    "REVENUECAT_WEBHOOK_AUTH_HEADER is not set; refusing webhook in production"
                )
            logger.warning("revenuecat_webhook_auth_disabled")
            return

        actual = (authorization_header or "").strip()
        if not secrets.compare_digest(actual, self.webhook_auth):
            raise PurchaseAuthError()

    # --------------------------------------------------------------- parsing
    def parse_webhook(self, payload: dict) -> WebhookEvent | None:
        event = payload.get("event") if isinstance(payload, dict) else None
        if not isinstance(event, dict):
            logger.warning("revenuecat_webhook_missing_event")
            return None

        event_id = event.get("id")
        event_type = (event.get("type") or "").upper()
        if not event_id or not event_type:
            logger.warning("revenuecat_webhook_missing_id_or_type", type=event_type)
            return None

        mapping = _EVENT_STATE_MAP.get(event_type)
        if mapping is None:
            logger.info("revenuecat_webhook_ignored", type=event_type, event_id=event_id)
            return None
        state, will_renew_override = mapping

        will_renew = will_renew_override
        if will_renew is None:
            # Fall back to the auto_resume / expiration signals on the event.
            will_renew = bool(event.get("auto_resume_at_ms")) or state.grants_access

        return WebhookEvent(
            event_id=str(event_id),
            type=event_type,
            state=state,
            user_ids=self._candidate_user_ids(event),
            entitlement_id=self._entitlement_id_for(event),
            product_id=event.get("product_id"),
            store=(event.get("store") or "").lower() or None,
            will_renew=will_renew,
            expires_at=_ms_to_datetime(event.get("expiration_at_ms")),
            event_timestamp_ms=event.get("event_timestamp_ms"),
        )

    def _entitlement_id_for(self, event: dict) -> str:
        ids = event.get("entitlement_ids")
        if isinstance(ids, list) and ids:
            return str(ids[0])
        return event.get("entitlement_id") or self.entitlement_id

    @staticmethod
    def _candidate_user_ids(event: dict) -> list[str]:
        """Every id that may identify this subscriber, deduped, anon ids dropped."""
        candidates: list[str] = []
        for key in ("app_user_id", "original_app_user_id"):
            value = event.get(key)
            if value:
                candidates.append(str(value))
        aliases = event.get("aliases")
        if isinstance(aliases, list):
            candidates.extend(str(a) for a in aliases if a)

        seen: set[str] = set()
        resolved: list[str] = []
        for uid in candidates:
            if uid in seen:
                continue
            if uid.lower().startswith("$rcanonymousid:"):
                continue  # anonymous - never our backend user
            seen.add(uid)
            resolved.append(uid)
        return resolved

    # ------------------------------------------------------ REST validation
    @property
    def rest_configured(self) -> bool:
        return bool(self.rest_api_key)

    def reconcile_event(self, event: WebhookEvent) -> WebhookEvent:
        """Reconcile a parsed webhook against authoritative REST state.

        Webhook payloads are replayable and carry only the triggering event, so
        relying on them alone risks acting on a stale or partial picture. When
        ``REVENUECAT_VALIDATE_VIA_REST=true`` and a REST key is configured, this
        re-fetches the subscriber and overrides the entitlement's ``expires_at``
        / ``state`` from the source of truth before it is persisted.

        Conservative and best-effort: returns ``event`` unchanged when disabled,
        unconfigured, missing a canonical user id, or when the REST call fails —
        the webhook-derived state is the safe fallback in every such case. It
        mutates ``event`` in place and also returns it for convenience.
        """
        if not (self.validate_via_rest and self.rest_configured) or not event.user_ids:
            return event
        subscriber = self.fetch_subscriber_state(event.user_ids[0])
        if subscriber is None:
            return event

        entitlements = subscriber.get("entitlements")
        ent = entitlements.get(event.entitlement_id) if isinstance(entitlements, dict) else None
        if not isinstance(ent, dict):
            # The authoritative record shows no such active entitlement.
            event.state = EntitlementState.EXPIRED
            event.will_renew = False
            event.expires_at = None
            return event

        expires_at = _parse_iso8601(ent.get("expires_date"))
        event.expires_at = expires_at  # None => lifetime/non-expiring
        if expires_at is not None and expires_at < datetime.now(UTC) and event.state.grants_access:
            # Truth says it has lapsed, regardless of which event fired.
            event.state = EntitlementState.EXPIRED
            event.will_renew = False
        return event

    def fetch_subscriber_state(self, app_user_id: str) -> dict | None:
        """Fetch authoritative customer info via REST API v1.

        Returns the raw ``subscriber`` object, or ``None`` when REST is not
        configured or the call fails. Used by :meth:`reconcile_event`; callers
        falling back to ``None`` should keep the webhook-derived state.
        """
        if not self.rest_configured:
            return None
        url = f"{self.rest_base_url}/v1/subscribers/{app_user_id}"
        headers = {"Authorization": f"Bearer {self.rest_api_key}"}
        try:
            response = httpx.get(url, headers=headers, timeout=self.rest_timeout)
            response.raise_for_status()
            return response.json().get("subscriber")
        except httpx.HTTPError as exc:
            logger.warning("revenuecat_rest_fetch_failed", app_user_id=app_user_id, error=str(exc))
            return None
