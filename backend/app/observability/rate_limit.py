"""In-memory sliding-window rate limiter (single-process).

NOTE: state is in-memory, so each instance has separate counters. Under any
multi-instance deployment (autoscaling, multiple workers) the *effective* limit
is ``N x max_requests`` and abuse controls are correspondingly weaker — a
determined caller just lands on different instances. Back this with a shared
store (e.g. Redis, which the ``CacheStore`` service already wraps) before
relying on it as a real abuse control in production.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass


@dataclass
class RateLimitResult:
    """Result of a rate-limit check, with the info needed for response headers."""

    allowed: bool
    limit: int
    remaining: int
    reset_after: float  # seconds until the window resets


# Cap on distinct keys held in memory. A flood of unique keys (e.g. spoofed /
# high-cardinality identifiers) would otherwise grow ``_hits`` without bound
# between the periodic windowed compactions. When the cap is exceeded we evict
# the keys with the fewest live hits first (cheapest, least-active offenders),
# which at worst grants a few extra requests to an evicted key — acceptable for
# an in-memory best-effort limiter.
_MAX_DISTINCT_KEYS = 100_000


class SlidingWindowLimiter:
    """Allow at most ``max_requests`` per ``window_seconds`` per key.

    Memory note: distinct keys are bounded by ``max_keys`` with simple eviction,
    so an attacker sending many unique keys can't grow state without limit.
    """

    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        max_keys: int = _MAX_DISTINCT_KEYS,
    ) -> None:
        self._max = max(1, max_requests)
        self._window = window_seconds
        self._max_keys = max(1, max_keys)
        self._hits: dict[str, deque[float]] = {}
        self._next_compaction_at = 0.0

    def allow(self, key: str) -> bool:
        """Return whether the request is allowed (bool convenience)."""
        return self.check(key).allowed

    def check(self, key: str) -> RateLimitResult:
        """Check the limit and return a detailed result for headers."""
        now = time.monotonic()
        self._compact(now)
        if key not in self._hits and len(self._hits) >= self._max_keys:
            self._evict(now)
        q = self._hits.setdefault(key, deque())
        self._prune(q, now)

        current_count = len(q)
        allowed = current_count < self._max
        if allowed:
            q.append(now)
            current_count += 1

        reset_after = self._window - (now - q[0]) if q else self._window
        return RateLimitResult(
            allowed=allowed,
            limit=self._max,
            remaining=max(0, self._max - current_count),
            reset_after=max(0, reset_after),
        )

    def _prune(self, q: deque[float], now: float) -> None:
        while q and now - q[0] > self._window:
            q.popleft()

    def _evict(self, now: float) -> None:
        """Make room when at the key cap: drop empty deques first, then the
        keys with the fewest live hits until back under the cap."""
        # Cheap pass: prune + drop anything already empty.
        for key in list(self._hits.keys()):
            self._prune(self._hits[key], now)
            if not self._hits[key]:
                del self._hits[key]
        if len(self._hits) < self._max_keys:
            return
        # Still over: evict least-active keys to bring us back under the cap.
        overflow = len(self._hits) - self._max_keys + 1
        for key in sorted(self._hits, key=lambda k: len(self._hits[k]))[:overflow]:
            del self._hits[key]

    def _compact(self, now: float) -> None:
        if now < self._next_compaction_at:
            return
        self._next_compaction_at = now + self._window
        for key in list(self._hits.keys()):
            q = self._hits[key]
            self._prune(q, now)
            if not q:
                del self._hits[key]


def rate_limit_headers(result: RateLimitResult) -> dict[str, str]:
    """Build ``X-RateLimit-*`` (+ ``Retry-After`` when blocked) headers."""
    headers = {
        "X-RateLimit-Limit": str(result.limit),
        "X-RateLimit-Remaining": str(result.remaining),
        "X-RateLimit-Reset": str(int(result.reset_after)),
    }
    if not result.allowed:
        headers["Retry-After"] = str(int(result.reset_after))
    return headers
