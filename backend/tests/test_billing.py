"""Tests for the in-app purchases / entitlements feature."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app.services.purchases.base as purchases_base
from app.api.v1.dependencies import require_auth
from app.main import app
from app.services.auth import AuthUser
from app.services.purchases import EntitlementState, get_entitlement_store
from app.services.purchases.base import Entitlement, WebhookEvent
from app.services.purchases.store import InMemoryEntitlementStore

WEBHOOK_SECRET = "Bearer test-secret"


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    """Enable RevenueCat with a fresh in-memory store for each test."""
    monkeypatch.setenv("IAP_PROVIDER", "revenuecat")
    monkeypatch.setenv("IAP_STORE", "memory")
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("REVENUECAT_WEBHOOK_AUTH_HEADER", WEBHOOK_SECRET)
    purchases_base._memory_store = None
    yield
    purchases_base._memory_store = None
    app.dependency_overrides.clear()


def _event(event_type, user_id="user-1", event_id="evt-1", **extra):
    return {
        "event": {
            "id": event_id,
            "type": event_type,
            "app_user_id": user_id,
            "entitlement_ids": ["pro"],
            "product_id": "pro.monthly",
            "store": "APP_STORE",
            **extra,
        }
    }


# --------------------------------------------------------------- webhook auth
def test_webhook_rejects_missing_auth():
    client = TestClient(app)
    resp = client.post("/api/v1/billing/webhook/revenuecat", json=_event("INITIAL_PURCHASE"))
    assert resp.status_code == 401


def test_webhook_rejects_wrong_auth():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/billing/webhook/revenuecat",
        json=_event("INITIAL_PURCHASE"),
        headers={"Authorization": "Bearer wrong"},
    )
    assert resp.status_code == 401


def test_webhook_accepts_valid_auth_and_activates():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/billing/webhook/revenuecat",
        json=_event("INITIAL_PURCHASE"),
        headers={"Authorization": WEBHOOK_SECRET},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "processed"
    assert body["applied"] is True

    store = get_entitlement_store()
    entitlement = store.get_entitlement("user-1", "pro")
    assert entitlement.state is EntitlementState.ACTIVE
    assert entitlement.is_active is True


def test_webhook_production_fails_closed_without_secret(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("REVENUECAT_WEBHOOK_AUTH_HEADER", raising=False)
    client = TestClient(app)
    resp = client.post(
        "/api/v1/billing/webhook/revenuecat",
        json=_event("INITIAL_PURCHASE"),
        headers={"Authorization": "anything"},
    )
    assert resp.status_code == 401


# --------------------------------------------------------------- idempotency
def test_webhook_is_idempotent():
    client = TestClient(app)
    payload = _event("INITIAL_PURCHASE", event_id="evt-dup")
    headers = {"Authorization": WEBHOOK_SECRET}

    first = client.post("/api/v1/billing/webhook/revenuecat", json=payload, headers=headers)
    second = client.post("/api/v1/billing/webhook/revenuecat", json=payload, headers=headers)

    assert first.json()["applied"] is True
    assert second.json()["applied"] is False
    assert second.json()["status"] == "duplicate"


def test_webhook_rejects_invalid_json():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/billing/webhook/revenuecat",
        content=b"not json",
        headers={"Authorization": WEBHOOK_SECRET, "Content-Type": "application/json"},
    )
    assert resp.status_code == 400


def test_webhook_ignores_unmapped_event():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/billing/webhook/revenuecat",
        json=_event("TRANSFER"),
        headers={"Authorization": WEBHOOK_SECRET},
    )
    assert resp.json()["status"] == "ignored"


def test_expiration_removes_access():
    client = TestClient(app)
    headers = {"Authorization": WEBHOOK_SECRET}
    client.post(
        "/api/v1/billing/webhook/revenuecat",
        json=_event("INITIAL_PURCHASE", event_id="e1", event_timestamp_ms=1000),
        headers=headers,
    )
    client.post(
        "/api/v1/billing/webhook/revenuecat",
        json=_event("EXPIRATION", event_id="e2", event_timestamp_ms=2000),
        headers=headers,
    )
    entitlement = get_entitlement_store().get_entitlement("user-1", "pro")
    assert entitlement.state is EntitlementState.EXPIRED
    assert entitlement.is_active is False


# -------------------------------------------------- expires_at enforcement (C2)
def test_active_with_future_expiry_grants_access():
    ent = Entitlement(
        user_id="u",
        state=EntitlementState.ACTIVE,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    assert ent.is_active is True


def test_active_past_expiry_denies_even_without_expiration_webhook():
    # Simulates a dropped EXPIRATION webhook: state still says ACTIVE but the
    # paid period has elapsed. Access must NOT be granted.
    ent = Entitlement(
        user_id="u",
        state=EntitlementState.ACTIVE,
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    assert ent.is_active is False


def test_grace_period_past_expiry_still_grants_access():
    # During a billing retry, expires_at is in the past by design — keep access.
    ent = Entitlement(
        user_id="u",
        state=EntitlementState.IN_GRACE_PERIOD,
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    assert ent.is_active is True


def test_active_without_expiry_grants_access():
    # Lifetime / non-expiring entitlement (expires_at is None).
    ent = Entitlement(user_id="u", state=EntitlementState.ACTIVE)
    assert ent.is_active is True


# ----------------------------------------------- REST reconciliation (I1)
def test_reconcile_is_noop_when_disabled():
    from app.services.purchases.revenuecat import RevenueCatProvider

    provider = RevenueCatProvider()  # validate_via_rest defaults off
    event = provider.parse_webhook(_event("INITIAL_PURCHASE"))
    assert event is not None
    reconciled = provider.reconcile_event(event)
    assert reconciled.state is EntitlementState.ACTIVE


def test_reconcile_downgrades_when_rest_shows_expired(monkeypatch):
    monkeypatch.setenv("REVENUECAT_VALIDATE_VIA_REST", "true")
    monkeypatch.setenv("REVENUECAT_REST_API_KEY", "rest-key")
    from app.services.purchases.revenuecat import RevenueCatProvider

    provider = RevenueCatProvider()
    past = (datetime.now(UTC) - timedelta(days=2)).isoformat().replace("+00:00", "Z")
    monkeypatch.setattr(
        provider,
        "fetch_subscriber_state",
        lambda _uid: {"entitlements": {"pro": {"expires_date": past}}},
    )

    event = provider.parse_webhook(_event("RENEWAL"))  # webhook claims ACTIVE
    assert event is not None
    reconciled = provider.reconcile_event(event)
    assert reconciled.state is EntitlementState.EXPIRED
    assert reconciled.will_renew is False


def test_reconcile_keeps_active_when_rest_shows_future_expiry(monkeypatch):
    monkeypatch.setenv("REVENUECAT_VALIDATE_VIA_REST", "true")
    monkeypatch.setenv("REVENUECAT_REST_API_KEY", "rest-key")
    from app.services.purchases.revenuecat import RevenueCatProvider

    provider = RevenueCatProvider()
    future = (datetime.now(UTC) + timedelta(days=30)).isoformat().replace("+00:00", "Z")
    monkeypatch.setattr(
        provider,
        "fetch_subscriber_state",
        lambda _uid: {"entitlements": {"pro": {"expires_date": future}}},
    )

    event = provider.parse_webhook(_event("RENEWAL"))
    assert event is not None
    reconciled = provider.reconcile_event(event)
    assert reconciled.state is EntitlementState.ACTIVE
    assert reconciled.expires_at is not None


# -------------------------------------------------------------- entitlements/me
def test_entitlements_me_requires_auth():
    client = TestClient(app)
    resp = client.get("/api/v1/billing/entitlements/me")
    assert resp.status_code == 401


def test_entitlements_me_returns_stored_state():
    app.dependency_overrides[require_auth] = lambda: AuthUser(id="user-1")
    store = get_entitlement_store()
    store.apply_event(
        WebhookEvent(
            event_id="x",
            type="INITIAL_PURCHASE",
            state=EntitlementState.ACTIVE,
            user_ids=["user-1"],
            entitlement_id="pro",
        )
    )
    client = TestClient(app)
    resp = client.get("/api/v1/billing/entitlements/me")
    assert resp.status_code == 200
    assert resp.json()["is_active"] is True
    assert resp.json()["state"] == "active"


# ---------------------------------------------------------- store unit tests
def test_store_resolves_aliases_to_one_user():
    store = InMemoryEntitlementStore()
    # Anonymous purchase, then the same subscriber logs in (aliased).
    store.apply_event(
        WebhookEvent(
            event_id="a1",
            type="INITIAL_PURCHASE",
            state=EntitlementState.ACTIVE,
            user_ids=["anon-123"],
            event_timestamp_ms=1000,
        )
    )
    store.apply_event(
        WebhookEvent(
            event_id="a2",
            type="RENEWAL",
            state=EntitlementState.ACTIVE,
            user_ids=["real-user", "anon-123"],  # original/aliases surfaced
            event_timestamp_ms=2000,
        )
    )
    # Both ids resolve to the same active entitlement.
    assert store.get_entitlement("real-user").is_active
    assert store.get_entitlement("anon-123").is_active


def test_store_drops_out_of_order_events():
    store = InMemoryEntitlementStore()
    store.apply_event(
        WebhookEvent(
            event_id="newer",
            type="EXPIRATION",
            state=EntitlementState.EXPIRED,
            user_ids=["u"],
            event_timestamp_ms=5000,
        )
    )
    _, applied = store.apply_event(
        WebhookEvent(
            event_id="older",
            type="RENEWAL",
            state=EntitlementState.ACTIVE,
            user_ids=["u"],
            event_timestamp_ms=1000,  # stale - must not reactivate
        )
    )
    assert applied is False
    assert store.get_entitlement("u").state is EntitlementState.EXPIRED


# ------------------------------------------------------- provider unit tests
def test_provider_strips_anonymous_ids_and_keeps_real_ones():
    from app.services.purchases.revenuecat import RevenueCatProvider

    provider = RevenueCatProvider()
    event = provider.parse_webhook(
        _event(
            "INITIAL_PURCHASE",
            user_id="real-user",
            original_app_user_id="$RCAnonymousID:abc",
            aliases=["real-user", "$RCAnonymousID:abc", "another-id"],
        )
    )
    assert event is not None
    assert "real-user" in event.user_ids
    assert "another-id" in event.user_ids
    assert all(not uid.startswith("$RCAnonymousID") for uid in event.user_ids)


def test_provider_maps_cancellation_to_active_no_renew():
    from app.services.purchases.revenuecat import RevenueCatProvider

    provider = RevenueCatProvider()
    event = provider.parse_webhook(_event("CANCELLATION"))
    assert event is not None
    assert event.state is EntitlementState.ACTIVE  # access until expiry
    assert event.will_renew is False
