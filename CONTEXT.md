# Flutter + FastAPI Scaffold

A production-ready scaffold/template generator: `setup.sh` renders a Flutter app and a FastAPI backend from `scaffold.config.yaml`. The architecture optimizes for being *copied and edited* — adding an integration (an auth provider, a purchase provider) should be a one-place edit, not a scavenger hunt across files.

**Genericity invariant**: every deepening must keep the *generated* app generic and driven by `scaffold.config.yaml` — never bake one app's policy into all generated apps. Enforcement decisions (rate limiting, resilience) are feature-flagged, default off. The generator (`setup.sh`, the config loader) is build-time tooling, not shipped into the generated app; it must stay data-driven, hardcoding no providers or features.

## Language

**Auth provider**:
A concrete adapter satisfying the `AuthProvider` interface (`verify_token`, `get_user`) for one identity service — Supabase, Firebase, Auth0, Clerk, Cognito. Each owns its own token verification (HS256 secret, Admin SDK, or RS256 + JWKS), so adapters are *not* uniform behind the interface.
_Avoid_: auth backend, auth service, IdP adapter.

**Auth provider registry**:
The single module (`backend/app/services/auth/registry.py`) mapping each provider **name** to its lazy import thunk and its required env vars. It is the one source of truth that `Settings` validation, the `_build_auth_provider` factory, the scaffold's provider check, and the test parametrization all derive from. Deliberately *shallow* in data — it dispatches and lists requirements; it does **not** hold claim maps or JWKS-URL derivation (those stay in each adapter to avoid leakage).
_Avoid_: provider table, provider map, auth config, provider factory (the factory *reads* the registry; it is not the registry).

**Required env vars** (`requires`):
The hard-required environment variables for a provider — the ones whose absence makes the adapter's `__init__` raise today (e.g. `SUPABASE_JWT_SECRET`; `COGNITO_USER_POOL_ID` + `COGNITO_CLIENT_ID`). Optional/defaulted vars (e.g. `COGNITO_REGION`) are not listed.
_Avoid_: config keys, settings, secrets.

**Provider config**:
A small typed dataclass holding one provider's settings (e.g. `CognitoConfig(user_pool_id, client_id, region)`), built from `Settings` via `from_settings()` and injected into the adapter's constructor. Replaces inline `os.getenv` so the constructor — not the environment — is the adapter's test surface.
_Avoid_: provider settings, config object, options.

**Config view**:
A cached, grouped read-surface over the flat `Settings` (e.g. `settings.auth`, `settings.observability`) built from the flat env-loaded fields. Nests the *Python access* surface for legibility without renaming env vars — the env var names remain the external contract. The auth view is composed of the per-provider [[Provider config]] objects.
_Avoid_: config section, settings group, namespace.

**Coherence gate**:
An env-agnostic startup validator that fails the boot when a selected provider's required env vars are absent — distinct from the prod-only production-hardening check. Reads the auth provider's `requires` from the registry. Catches misconfiguration at boot rather than at first request.
_Avoid_: validation, settings check, hardening (hardening is the separate prod-only check).

**Observability coordinator**:
A single `configure_observability(app, settings)` seam that wires all of `observability/` (sentry, tracing, metrics, health, and the rate-limit/resilience primitives) and owns the enable/disable decisions, reducing module init functions to pure mechanism. `configure_logging()` stays at top-of-`main` (it must run before other imports emit logs) and is *not* part of this seam. Per the genericity invariant, rate-limit/resilience are only activated when a `scaffold.config.yaml` feature flag asks for them.
_Avoid_: observability manager, telemetry service, observability layer.

**Config loader**:
The build-time `scripts/load_config.py` that parses `scaffold.config.yaml` with PyYAML, validates it against the auth provider registry and required fields, and emits shell-sourceable `KEY=value` lines for `setup.sh` to `eval`. Replaces the brittle inline AWK extraction. `setup.sh` stays the orchestrator; the loader is pure, data-driven mechanism.
_Avoid_: parser, config reader, yaml parser.

**Disabled auth (`none`)**:
A sentinel, not a provider. `auth_provider="none"` (or empty) makes the factory return `None`; it lives outside the registry, which holds only real providers. Validation allows `set(PROVIDERS) | {"none"}`.
_Avoid_: null provider, anonymous provider.

## Example dialogue

> **Dev:** I'm adding Okta. Where does the name list live?
> **Maintainer:** One place now — the auth provider registry. Add an entry: `"okta"` → its import thunk and its required env vars. Settings validation, the factory, the scaffold check, and the test parametrization all read from it.
> **Dev:** Do I put the JWKS URL logic in the registry too?
> **Maintainer:** No — that stays in the Okta adapter. The registry is shallow on purpose: it dispatches and lists `requires`. Claim maps and JWKS derivation differ too much across providers to live as registry data without leaking.
> **Dev:** And disabling auth?
> **Maintainer:** `none` is a sentinel, not a registry entry. The factory short-circuits it to `None`.
