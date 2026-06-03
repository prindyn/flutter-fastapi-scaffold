"""Tests for the security/resilience infrastructure bundle."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.middleware import RequestSizeLimitMiddleware, SecurityHeadersMiddleware
from app.observability.client_ip import get_client_ip
from app.observability.logging import SanitizingProcessor
from app.observability.rate_limit import (
    SlidingWindowLimiter,
    rate_limit_headers,
)
from app.observability.resilience import (
    AsyncCircuitBreaker,
    CircuitOpenError,
    is_upstream_failure,
)
from app.services.cache import CacheStore
from app.services.pii_redactor import redact_pii


# --------------------------------------------------------------- middleware
def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestSizeLimitMiddleware, max_body_size=100)
    app.add_middleware(SecurityHeadersMiddleware, production=True, csp="default-src 'self'")

    @app.post("/echo")
    async def echo(request: Request):
        return {"len": len(await request.body())}

    @app.get("/html")
    async def html():
        from fastapi.responses import HTMLResponse

        return HTMLResponse("<p>hi</p>")

    return app


def test_security_headers_present():
    resp = TestClient(_app()).get("/html")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "strict-transport-security" in resp.headers  # production=True
    assert resp.headers["content-security-policy"] == "default-src 'self'"


def test_xss_protection_header_disabled():
    # Modern OWASP guidance: the legacy XSS auditor is disabled ("0").
    resp = TestClient(_app()).get("/html")
    assert resp.headers["x-xss-protection"] == "0"


def test_csp_only_on_html():
    resp = TestClient(_app()).post("/echo", content=b"hi")
    assert "content-security-policy" not in resp.headers  # JSON response


def test_request_size_limit_content_length():
    resp = TestClient(_app()).post("/echo", content=b"x" * 200)
    assert resp.status_code == 413


def test_request_size_limit_allows_small():
    resp = TestClient(_app()).post("/echo", content=b"ok")
    assert resp.status_code == 200
    assert resp.json()["len"] == 2


def test_request_size_limit_streamed_no_content_length():
    """Chunked/streamed oversized body (no Content-Length) must still 413.

    Drives the middleware ASGI interface directly so we control the receive
    sequence and omit Content-Length entirely.
    """

    async def downstream_app(scope, receive, send):
        # Mimic an app that reads the body to completion, then responds. With an
        # oversized body the middleware should intercept and send a 413; this
        # app's own response (if it ever ran) must be suppressed.
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] == "http.request" and not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    mw = RequestSizeLimitMiddleware(downstream_app, max_body_size=100)

    # No content-length header → forces the streamed path.
    scope = {"type": "http", "method": "POST", "path": "/echo", "headers": []}

    chunks = [
        {"type": "http.request", "body": b"x" * 60, "more_body": True},
        {"type": "http.request", "body": b"x" * 60, "more_body": True},
        {"type": "http.request", "body": b"x" * 60, "more_body": False},
    ]
    sent: list[dict] = []

    async def receive():
        return chunks.pop(0) if chunks else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    asyncio.run(mw(scope, receive, send))

    starts = [m for m in sent if m["type"] == "http.response.start"]
    assert len(starts) == 1  # exactly one response
    assert starts[0]["status"] == 413


# --------------------------------------------------------------- client IP
def _request(client_ip: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "client": (client_ip, 0), "headers": headers})


def test_client_ip_ignores_untrusted_xff(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "trust_proxy_headers", False)
    assert get_client_ip(_request("203.0.113.9", xff="1.2.3.4")) == "203.0.113.9"


def test_client_ip_trusts_xff_from_allowlisted_proxy(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxy_ips", ["10.0.0.1"])
    assert get_client_ip(_request("10.0.0.1", xff="1.2.3.4, 10.0.0.1")) == "1.2.3.4"


def test_client_ip_trusts_proxy_in_cidr_range(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxy_ips", ["10.0.0.0/8"])
    # Peer inside the CIDR → header trusted.
    assert get_client_ip(_request("10.9.8.7", xff="1.2.3.4")) == "1.2.3.4"
    # Peer outside the CIDR → header ignored, direct IP used.
    assert get_client_ip(_request("203.0.113.5", xff="1.2.3.4")) == "203.0.113.5"


# --------------------------------------------------------------- rate limiter
def test_rate_limiter_blocks_over_limit():
    limiter = SlidingWindowLimiter(max_requests=2, window_seconds=60)
    assert limiter.allow("k")
    assert limiter.allow("k")
    result = limiter.check("k")
    assert not result.allowed
    headers = rate_limit_headers(result)
    assert headers["X-RateLimit-Limit"] == "2"
    assert "Retry-After" in headers


def test_rate_limiter_bounds_distinct_keys():
    # Memory growth is capped: a flood of unique keys can't grow state unbounded.
    limiter = SlidingWindowLimiter(max_requests=5, window_seconds=60, max_keys=10)
    for i in range(1000):
        limiter.allow(f"key-{i}")
    assert len(limiter._hits) <= 10


# --------------------------------------------------------------- circuit breaker
def test_circuit_opens_after_threshold():
    breaker = AsyncCircuitBreaker(name="t", failure_threshold=2, should_trip=lambda _: True)

    async def boom():
        raise RuntimeError("down")

    async def run():
        for _ in range(2):
            with pytest.raises(RuntimeError):
                await breaker.call(boom)
        with pytest.raises(CircuitOpenError):
            await breaker.call(boom)

    asyncio.run(run())


def test_circuit_half_open_admits_single_probe_then_closes_on_success():
    breaker = AsyncCircuitBreaker(
        name="t", failure_threshold=1, recovery_seconds=0, should_trip=lambda _: True
    )

    async def boom():
        raise RuntimeError("down")

    async def ok():
        return "ok"

    async def run():
        with pytest.raises(RuntimeError):
            await breaker.call(boom)  # opens (threshold=1)
        # recovery_seconds=0 → immediately half-open. A successful probe closes it.
        assert await breaker.call(ok) == "ok"
        # Closed again: normal calls pass straight through.
        assert await breaker.call(ok) == "ok"

    asyncio.run(run())


def test_circuit_half_open_reopens_when_probe_fails():
    breaker = AsyncCircuitBreaker(
        name="t", failure_threshold=1, recovery_seconds=0, should_trip=lambda _: True
    )

    async def boom():
        raise RuntimeError("down")

    async def run():
        with pytest.raises(RuntimeError):
            await breaker.call(boom)  # opens
        # Half-open probe fails → cooldown re-arms (the probe itself raises).
        with pytest.raises(RuntimeError):
            await breaker.call(boom)

    asyncio.run(run())


def test_is_upstream_failure_classification():
    assert is_upstream_failure(httpx.ConnectTimeout("x")) is True
    assert is_upstream_failure(ValueError("local")) is False


# --------------------------------------------------------------- cache
def test_cache_memory_fallback_roundtrip(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "redis_url", None)
    cache = CacheStore()
    cache.set("k", {"a": 1}, ttl_seconds=60)
    assert cache.get("k") == {"a": 1}
    cache.delete("k")
    assert cache.get("k") is None


def test_cache_memory_ttl_expiry(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "redis_url", None)
    cache = CacheStore()
    cache.set("k", 1, ttl_seconds=0)
    assert cache.get("k") is None  # already expired


# --------------------------------------------------------------- sanitizer
def test_sanitizer_redacts_secrets_and_emails():
    proc = SanitizingProcessor()
    out = proc(
        None,
        "info",
        {
            "password": "hunter2",
            "msg": "contact a@b.com please",
            "error": "boom at user@x.io",
            "count": 5,
        },
    )
    assert out["password"] == "[REDACTED]"
    assert "a@b.com" not in out["msg"]
    assert out["error"] == "[REDACTED]"  # full-value redact key
    assert out["count"] == 5


def test_sanitizer_redacts_full_pii_in_arbitrary_field():
    # Phones/cards/SSNs in arbitrary (non-email, non-secret) fields are scrubbed
    # centrally via redact_pii.
    proc = SanitizingProcessor()
    out = proc(
        None,
        "info",
        {"note": "call me at (555) 123-4567 ssn 123-45-6789"},
    )
    assert "555" not in out["note"]
    assert "123-45-6789" not in out["note"]


def test_loki_queue_processor_enqueues_and_passes_through():
    from app.observability import logging as log_mod

    # Drain anything left over.
    while not log_mod.log_queue.empty():
        log_mod.log_queue.get_nowait()

    event = {"event": "hi", "level": "info"}
    out = log_mod._loki_queue_processor(None, "info", event)
    assert out is event  # unchanged, same object
    queued = log_mod.log_queue.get_nowait()
    assert queued == {"event": "hi", "level": "info"}


# --------------------------------------------------------------- settings guard
def test_settings_rejects_default_secret_in_production():
    from app.config.settings import Settings

    with pytest.raises(ValueError):
        Settings(env="production", secret_key="change-me-in-production")


def test_settings_rejects_wildcard_proxy_in_production():
    from app.config.settings import Settings

    with pytest.raises(ValueError):
        Settings(
            env="production",
            secret_key="a-strong-unique-value",
            trust_proxy_headers=True,
            trusted_proxy_ips=["*"],
        )


def test_settings_production_ok_with_strong_secret():
    from app.config.settings import Settings

    s = Settings(env="production", secret_key="a-strong-unique-value")
    assert s.is_production


def test_settings_dev_unaffected_by_defaults():
    from app.config.settings import Settings

    s = Settings(env="development")  # default placeholder secret is fine in dev
    assert not s.is_production


# --------------------------------------------------------------- pii redactor
def test_redact_pii_strips_pii_keeps_workout_numbers():
    text = "email me at jo@ex.com or call (555) 123-4567"
    out = redact_pii(text)
    assert "jo@ex.com" not in out
    assert "555" not in out
    # Plain small numbers must survive.
    assert redact_pii("21-15-9 reps at 95 lb") == "21-15-9 reps at 95 lb"
