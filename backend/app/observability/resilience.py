"""Async circuit breaker for external/upstream calls (LLM, payment, email …).

Opens after repeated upstream failures and short-circuits for a cooldown period
so a degraded dependency is not hammered. Construct one breaker per dependency
and wrap calls with ``await breaker.call(lambda: client.do_thing())``.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx

T = TypeVar("T")
ExceptionPredicate = Callable[[BaseException], bool]


class CircuitOpenError(Exception):
    """Raised when the circuit is open and the call is not attempted."""


def _walk_exception_chain(exc: BaseException):
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def is_upstream_failure(exc: BaseException) -> bool:
    """Default trip predicate: only transport/5xx failures count.

    Local validation/schema errors surface to the caller without opening the
    circuit for unrelated requests. Walks the exception chain so a wrapped
    transport error still trips.
    """
    for candidate in _walk_exception_chain(exc):
        if isinstance(candidate, CircuitOpenError):
            return False
        # RequestError covers transport failures incl. all timeouts.
        if isinstance(candidate, httpx.RequestError):
            return True
        status_code = getattr(candidate, "status_code", None)
        if isinstance(status_code, int) and status_code >= 500:
            return True
    return False


class AsyncCircuitBreaker:
    """A closed/open/half-open circuit breaker guarded by an asyncio lock.

    When the cooldown elapses the breaker goes *half-open*: it admits exactly
    one trial call and keeps rejecting everyone else. If that probe succeeds the
    circuit closes; if it fails the cooldown restarts. This avoids the
    thundering-herd a plain reset would cause, where every caller waiting on the
    cooldown is admitted at once against a still-degraded dependency.
    """

    def __init__(
        self,
        *,
        name: str,
        failure_threshold: int = 5,
        recovery_seconds: float = 30.0,
        should_trip: ExceptionPredicate | None = None,
    ) -> None:
        self._name = name
        self._failure_threshold = max(1, failure_threshold)
        self._recovery_seconds = recovery_seconds
        self._should_trip = should_trip or is_upstream_failure
        self._failures = 0
        self._opened_at: float | None = None
        self._half_open_in_flight = False
        self._lock = asyncio.Lock()

    async def call(self, fn: Callable[[], Awaitable[T]]) -> T:
        is_probe = False
        async with self._lock:
            if self._opened_at is not None:
                if time.monotonic() - self._opened_at < self._recovery_seconds:
                    raise CircuitOpenError(
                        f"circuit_open:{self._name} (retry after {self._recovery_seconds}s)"
                    )
                # Cooldown elapsed → half-open. Admit a single probe; reject the
                # rest until it resolves.
                if self._half_open_in_flight:
                    raise CircuitOpenError(
                        f"circuit_open:{self._name} (half-open probe in progress)"
                    )
                self._half_open_in_flight = True
                is_probe = True

        try:
            result = await fn()
        except Exception as exc:
            async with self._lock:
                if is_probe:
                    self._half_open_in_flight = False
                    if self._should_trip(exc):
                        # Probe confirmed the dependency is still down → re-arm
                        # the cooldown from now.
                        self._opened_at = time.monotonic()
                elif self._should_trip(exc):
                    self._failures += 1
                    if self._failures >= self._failure_threshold:
                        self._opened_at = time.monotonic()
            raise
        async with self._lock:
            # Success (closed-state call or a half-open probe) → fully close.
            self._half_open_in_flight = False
            self._failures = 0
            self._opened_at = None
        return result
