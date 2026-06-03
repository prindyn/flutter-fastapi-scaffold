"""JSON cache with a Redis primary and an in-memory fallback.

Uses ``settings.redis_url`` when set. On any Redis error the client is dropped
and the store transparently falls back to a TTL'd in-process dict, so
development and tests work with no Redis running and a cache outage never
hard-fails a request. Values are JSON-serialized.
"""

from __future__ import annotations

import json
import time
from typing import Any

import structlog

from app.config import settings

logger = structlog.get_logger()


class CacheStore:
    """Best-effort JSON cache; never raises on backend errors."""

    def __init__(self) -> None:
        self._redis: Any | None = None
        self._redis_ready = False
        self._memory: dict[str, tuple[float, str]] = {}  # key -> (expires_at, json)

    def _client(self) -> Any | None:
        if self._redis_ready:
            return self._redis
        self._redis_ready = True
        if not settings.redis_url:
            return None
        try:
            import redis

            self._redis = redis.Redis.from_url(
                settings.redis_url,
                socket_timeout=0.5,
                socket_connect_timeout=0.5,
                decode_responses=True,
            )
        except Exception as exc:  # pragma: no cover - import/connect guard
            logger.warning("cache_redis_init_failed", error=str(exc))
            self._redis = None
        return self._redis

    def _drop_client(self) -> None:
        self._redis = None
        self._redis_ready = True

    def get(self, key: str) -> Any | None:
        client = self._client()
        if client is not None:
            try:
                raw = client.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception as exc:
                logger.warning("cache_get_failed", error=str(exc))
                self._drop_client()
        return self._memory_get(key)

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        payload = json.dumps(value)
        client = self._client()
        if client is not None:
            try:
                client.set(key, payload, ex=ttl_seconds)
                return
            except Exception as exc:
                logger.warning("cache_set_failed", error=str(exc))
                self._drop_client()
        self._memory[key] = (time.monotonic() + ttl_seconds, payload)

    def delete(self, key: str) -> None:
        client = self._client()
        if client is not None:
            try:
                client.delete(key)
                return
            except Exception as exc:
                logger.warning("cache_delete_failed", error=str(exc))
                self._drop_client()
        self._memory.pop(key, None)

    def _memory_get(self, key: str) -> Any | None:
        entry = self._memory.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if time.monotonic() >= expires_at:
            self._memory.pop(key, None)
            return None
        return json.loads(payload)
