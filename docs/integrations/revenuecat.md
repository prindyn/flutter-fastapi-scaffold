# RevenueCat In-App Purchases

End-to-end subscription / entitlement support for the Flutter app and FastAPI
backend, built on [RevenueCat](https://www.revenuecat.com/).

The design follows RevenueCat's recommended
[Common Architecture](https://www.revenuecat.com/docs/guides/common-architecture):
**your backend is the source of truth for entitlements.** The client SDK drives
the purchase UX, RevenueCat sends webhooks to the backend, the backend persists
entitlement state, and the app gates premium content by asking the backend -
never by trusting the client alone.

```
┌────────────┐  purchase   ┌─────────────┐  webhook   ┌──────────────────┐
│  Flutter   │ ──────────▶ │ App / Play  │ ─────────▶ │ RevenueCat       │
│  + RC SDK  │             │  Store      │            │                  │
└─────┬──────┘             └─────────────┘            └────────┬─────────┘
      │ GET /billing/entitlements/me                           │ POST webhook
      │ (gate on server truth)                                 ▼
      │                                              ┌──────────────────────┐
      └────────────────────────────────────────────▶│ FastAPI backend      │
                                                     │ EntitlementStore     │
                                                     │ (source of truth)    │
                                                     └──────────────────────┘
```

## What ships

**Backend** (`backend/app/`)
- `services/purchases/` — provider factory + `RevenueCatProvider` (webhook auth,
  event→state mapping, user-id resolution, optional REST validation) and the
  `EntitlementStore` (in-memory + SQLAlchemy).
- `models/entitlement.py` — SQLAlchemy models (only used by the SQLAlchemy store).
- `api/v1/endpoints/billing.py` — `POST /billing/webhook/revenuecat`,
  `GET /billing/entitlements/me`.
- `api/v1/dependencies.py` — `require_entitlement("pro")` route gate.

**Flutter** (`flutter/lib/features/purchases/`)
- `purchases_config.dart`, `purchases_bootstrap.dart` — env-driven config + SDK init.
- `purchases_service.dart` — abstraction over the RevenueCat SDK.
- `entitlement.dart` — entitlement model + backend client.
- `purchases_controller.dart` — `ChangeNotifier` orchestrating identity, refresh, restore.
- `paywall_screen.dart` — hosted paywall helper + a gated `PaywallScreen`.

The Flutter slice + RevenueCat SDKs are **opt-in**: they're only generated when
`features.in_app_purchases.enabled: true` in `scaffold.config.yaml` at setup
time. The backend pieces always ship but stay inert until `IAP_PROVIDER=revenuecat`.

## Enable it

### 0. Before running `setup.sh`
```yaml
# scaffold.config.yaml
features:
  in_app_purchases:
    enabled: true        # includes the Flutter slice + uncomments the SDK deps
```
(Already generated the project? Either re-run setup, or manually uncomment
`purchases_flutter`/`purchases_ui_flutter` in `pubspec.yaml` and keep
`lib/features/purchases/`.)

### 1. RevenueCat dashboard
1. Create a project; add your App Store / Play Store apps and products.
2. Create an **entitlement** (default identifier `pro`) and attach your products.
3. Copy the **public SDK keys**: `appl_…` (iOS) and `goog_…` (Android).
4. Under **Integrations → Webhooks**, add your backend URL
   `https://your-api/api/v1/billing/webhook/revenuecat` and set an
   **Authorization header** value (a long random secret, e.g. `Bearer <token>`).
   This is the *only* webhook auth RevenueCat offers — there is no signature.
5. (Optional) Create a **REST API v1 secret key** for server-side validation.

### 2. Backend `.env`
```dotenv
IAP_PROVIDER=revenuecat
IAP_STORE=memory                 # use sqlalchemy in production (see below)
IAP_ENTITLEMENT_ID=pro
REVENUECAT_WEBHOOK_AUTH_HEADER=Bearer <the-secret-from-step-4>
# Optional server-side validation:
# REVENUECAT_REST_API_KEY=<v1 secret key>
```
> **Production:** the webhook **fails closed** when `REVENUECAT_WEBHOOK_AUTH_HEADER`
> is unset and `ENV=production`, so a misconfigured deploy can never accept
> unauthenticated webhooks. Always set the secret in production.

### 3. Flutter `.env`
```dotenv
IAP_ENABLED=true
IAP_ENTITLEMENT_ID=pro
REVENUECAT_APPLE_API_KEY=appl_xxxxxxxxxxxx
REVENUECAT_GOOGLE_API_KEY=goog_xxxxxxxxxxxx
```

### 4. Android setup
RevenueCat Paywalls require:
- `MainActivity` to extend `FlutterFragmentActivity` (not `FlutterActivity`),
  otherwise you get a `PAYWALLS_MISSING_WRONG_ACTIVITY` runtime error.
- `minSdkVersion >= 23` in `android/app/build.gradle`.

### 5. Wire identity (important)
RevenueCat must use the **same user id as your backend auth**, so webhooks
resolve to the right user. Provide the controller your auth token + user id:

```dart
final purchases = PurchasesController(
  tokenProvider: () async =>
      Supabase.instance.client.auth.currentSession?.accessToken,
);

// On sign-in / sign-out:
await purchases.bindUser(userId: signedInUser?.id); // null => signed out
```

Expose it with `provider` (or your state solution) and gate content:

```dart
// Show plans only when the user lacks the entitlement:
await Paywall.presentIfNeeded(purchases);

// Gate a screen on the server-verified entitlement:
PaywallScreen(controller: purchases, unlocked: const PremiumHome());

// Or check directly (backed by the backend, not the SDK):
if (purchases.isEntitled) { ... }
```

Backend route gating:

```python
from app.api.v1.dependencies import require_entitlement

@router.get("/premium", dependencies=[Depends(require_entitlement("pro"))])
async def premium_only(): ...
```

## Persistence: in-memory vs SQLAlchemy

| `IAP_STORE` | Use for | Durable? |
|-------------|---------|----------|
| `memory` (default) | local dev, tests, demos | No — lost on restart |
| `sqlalchemy` | production | Yes — uses `DATABASE_URL` |

For `sqlalchemy`, generate a migration for the models in
`app/models/entitlement.py` (the tables `entitlements`,
`purchase_processed_events`, `purchase_user_aliases`) with Alembic before
deploying.

## How webhooks are processed

- **Auth:** constant-time compare of the `Authorization` header against
  `REVENUECAT_WEBHOOK_AUTH_HEADER`.
- **Idempotency:** RevenueCat delivers at-least-once and reuses the event `id`
  on retries, so each `id` is processed once.
- **Ordering:** events older than the last applied event (`event_timestamp_ms`)
  are dropped, so a delayed `RENEWAL` can't resurrect an expired subscription.
- **Aliasing:** the user is resolved across `app_user_id`, `original_app_user_id`
  **and** `aliases` — required because a subscriber's id changes when an
  anonymous user logs in.

Event → entitlement state:

| RevenueCat event | State | Grants access |
|------------------|-------|---------------|
| `INITIAL_PURCHASE`, `RENEWAL`, `PRODUCT_CHANGE`, `UNCANCELLATION` | `active` | ✅ |
| `NON_RENEWING_PURCHASE`, `SUBSCRIPTION_EXTENDED` | `active` | ✅ |
| `CANCELLATION` | `active` (until expiry, `will_renew=false`) | ✅ |
| `BILLING_ISSUE` | `in_grace_period` | ✅ |
| `EXPIRATION` | `expired` | ❌ |
| `REFUND`, `REVOKE` | `revoked` | ❌ |

### Known limitation: subscription transfers

When a subscription transfers between two different backend users (e.g. a user
re-purchases under a new account), this template links every id RevenueCat
reports on an event to one canonical user — it does **not** implement an
anti-"subscription sharing" transfer guard. If your product is high-value and
abuse-sensitive, add a check in `EntitlementStore.apply_event` that refuses to
move an active entitlement to a new canonical user (revoke-then-grant), and
listen for the `TRANSFER` event type.

### Optional: REST validation
With `REVENUECAT_REST_API_KEY` set, `RevenueCatProvider.fetch_subscriber_state()`
can fetch authoritative customer info (REST API v1
`GET /subscribers/{app_user_id}`) instead of trusting the webhook payload alone —
the more robust path RevenueCat recommends. (v2 uses per-project endpoints and a
separate secret key with a mandatory `Bearer` prefix; v1 is the simpler default
here.)

## Testing

- Backend: `backend/tests/test_billing.py` covers webhook auth, idempotency,
  ordering, aliasing, event mapping, and route gating against the in-memory
  store — no store credentials needed.
- Sandbox purchases: use
  [StoreKit testing](https://www.revenuecat.com/blog/engineering/storekit-testing-in-xcode/)
  on iOS and Play sandbox testers on Android. In CI, prefer mocking
  `PurchasesService` rather than hitting the real stores.

## Removing the feature

If your app has no purchases: delete `flutter/lib/features/purchases/`, remove
`purchases_flutter` / `purchases_ui_flutter` from `pubspec.yaml` and the
`configurePurchases()` call in `main.dart`, drop `billing` from
`app/api/v1/router.py`, and delete `app/services/purchases/`,
`app/models/entitlement.py`, `app/schemas/billing.py`,
`app/api/v1/endpoints/billing.py`.

> Version note: pinned to `purchases_flutter` / `purchases_ui_flutter` `^10.2.0`.
> v10 raised Android `minSdk` to 23 and changed consumable restore behavior —
> check the [changelog](https://pub.dev/packages/purchases_ui_flutter/changelog)
> before bumping.
