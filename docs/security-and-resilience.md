# Security & Resilience Toolkit

Horizontal infrastructure every production app wants, shipped ready-to-use.
Most pieces are inert/no-op until configured, so they cost nothing until you
need them.

## Verification gates (`scripts/gates.py` + `gates.toml`)

One agent-friendly CLI over your lint/test/analyze commands.

```bash
python3 scripts/gates.py run      # run all gates; stop at first failure
python3 scripts/gates.py context  # Markdown summary for the next agent turn
python3 scripts/gates.py list     # show configured gates
```

`run` writes `.gates/discharge_report.json` with output tails and a copy-paste
repro command for the failing gate. `context` re-runs automatically if the last
report is stale (>5 min) or failed. Edit `gates.toml` to match your stack
(add/remove `[[gates]]`, set `enabled = false` to skip one).

## Backend (FastAPI)

| Module | What it gives you | Wiring |
|--------|-------------------|--------|
| `middleware/security_headers.py` | A-grade security headers; prod-gated HSTS; opt-in CSP | wired in `main.py` (`production=settings.is_production`) |
| `middleware/request_size_limit.py` | 413 on oversized bodies — `Content-Length` fast path **and** streamed byte count (chunked-safe) | wired in `main.py` |
| `api/error_handlers.py` | Uncaught errors → `{detail, request_id}` 500 + `X-Request-Id`; full exception logged, never leaked | `register_exception_handlers(app)` in `main.py` |
| `observability/logging.py` | `SanitizingProcessor` redacts secret keys, email values, and full-value `error`/`body`/`traceback` keys | already in the structlog pipeline |
| `services/errors.py` | `SafeUserError` — marks a message safe to surface verbatim | raise from service code; map at the HTTP edge |
| `services/pii_redactor.py` | `redact_pii(text)` — strip emails/phones/CCs/SSNs before logging/storing/forwarding | call on free text |
| `observability/resilience.py` | `AsyncCircuitBreaker` for upstreams (LLM/payment/email) | one breaker per dependency; `await breaker.call(fn)` |
| `services/cache.py` | `CacheStore` — Redis primary, in-memory TTL fallback, never raises | uses `REDIS_URL`; works with none set |
| `observability/rate_limit.py` | `SlidingWindowLimiter` + `rate_limit_headers()` | per-route throttling |
| `observability/client_ip.py` | `get_client_ip()` — trusts `X-Forwarded-For` only from allow-listed proxies | set `TRUST_PROXY_HEADERS` + `TRUSTED_PROXY_IPS` behind a proxy |
| `api/v1/endpoints/feedback.py` | Anonymous, IP-rate-limited `POST /api/v1/feedback` | registered in `router.py`; swap the log line for your sink |

**Reverse-proxy note:** behind Render/Fly/Cloudflare, set `TRUST_PROXY_HEADERS=true`
and list your proxy IPs in `TRUSTED_PROXY_IPS` (or `["*"]` only if every request
arrives via a trusted proxy). Otherwise IP-based limits can be spoofed.

## Flutter

> **Opt-in:** `secure_screen.dart` + `integrity_check.dart` (and their native deps
> `screen_protector` / `flutter_jailbreak_detection`) are only generated when
> `features.mobile_hardening.enabled: true` in `scaffold.config.yaml`. Everything
> else below is always shipped (lightweight, useful in any app).

| File | What it gives you |
|------|-------------------|
| `core/observability/observability.dart` | `configureObservability(appRunner)` — wraps `runApp` so Sentry captures async, build, and platform-channel errors; drops user-side noise via `shouldDropEvent`. No-op without `--dart-define=SENTRY_DSN`. Wired in `main.dart`. |
| `core/security/secure_storage_service.dart` | Keychain/keystore wrapper (`SecureStorageService`), with `.test()` in-memory variant |
| `core/security/secure_screen.dart` | `SecureScreenMixin` — `FLAG_SECURE` / iOS secure overlay; drop on any sensitive `State` |
| `core/security/integrity_check.dart` | `IntegrityCheck.reportToSentry()` — non-blocking root/jailbreak + dev-mode probe as a Sentry breadcrumb |
| `core/security/installation_identity_service.dart` | Stable anonymous install UUID for `X-Installation-Id` / fraud signals |
| `features/feedback/bug_report_link.dart` | `buildBugReportUri()` — mailto / GitHub issue / form link with app+OS context pre-filled. Set `BUG_REPORT_DESTINATION` in `.env`. |
| `features/feedback/feedback_api.dart` | `FeedbackApi` — posts to the backend feedback endpoint |

**Sentry DSN** is a compile-time define (known before init), not a `.env` value:

```bash
flutter run --dart-define=SENTRY_DSN=https://... --dart-define=ENV=production
```

Call `IntegrityCheck.reportToSentry()` once after startup if you want the
root/jailbreak signal. Apply `SecureScreenMixin` only to screens showing
secrets — it blocks legitimate screenshots too.

## Removing pieces you don't need

Each item is independent. Delete the file, drop any wiring in `main.py` /
`main.dart` / `router.py`, and remove the dep (for Flutter: `flutter_secure_storage`,
`uuid`, `screen_protector`, `flutter_jailbreak_detection`). The backend pieces add
no new dependencies beyond what the scaffold already ships.
