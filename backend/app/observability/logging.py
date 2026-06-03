"""
Structured JSON logging with structlog.

Optionally ships logs to Grafana Cloud Loki via HTTP.
"""

import os
import queue
import re
import sys
import threading
from typing import Any

import structlog
from structlog.typing import EventDict

from app.services.pii_redactor import redact_pii

# Module-level queue for the Loki shipper. It stays unused (and the shipper
# thread is never started) unless Loki env is configured in configure_logging().
log_queue: queue.Queue = queue.Queue(maxsize=10000)

# Sensitive fields to redact
SENSITIVE_FIELDS = {
    "password",
    "token",
    "api_key",
    "secret",
    "authorization",
    "cookie",
    "jwt",
    "access_token",
    "refresh_token",
}

# Keys whose string values often carry user content, provider errors, or stack
# material — redact the whole value rather than guessing at substructure.
_FULL_VALUE_REDACT_KEYS = re.compile(
    r"(^|_)(error|exception|traceback|body|response|fault|reason|detail|exc|stack)$",
    re.IGNORECASE,
)
_EMAIL_LIKE = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
_REDACTED = "[REDACTED]"


class SanitizingProcessor:
    """Redacts sensitive fields and email-like values from log entries."""

    def __call__(self, logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
        for key in list(event_dict.keys()):
            if any(sensitive in key.lower() for sensitive in SENSITIVE_FIELDS):
                event_dict[key] = _REDACTED
                continue
            value = event_dict[key]
            if not isinstance(value, str):
                continue
            if _FULL_VALUE_REDACT_KEYS.search(key):
                event_dict[key] = _REDACTED
                continue
            if _EMAIL_LIKE.search(value):
                value = _EMAIL_LIKE.sub(_REDACTED, value)
            # Centralized full-PII scrub (phones / cards / SSNs) on any remaining
            # string value, so PII is caught regardless of field name. redact_pii
            # is idempotent and cheap enough to run on every string field.
            event_dict[key] = redact_pii(value)
        return event_dict


def _loki_queue_processor(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """Enqueue a copy of the rendered event for the Loki shipper.

    Drop-on-full and never blocks; returns ``event_dict`` unchanged so it can
    sit near the end of the processor chain without affecting other output.
    """
    try:
        log_queue.put_nowait(dict(event_dict))
    except queue.Full:
        pass
    return event_dict


def configure_logging():
    """Configure structlog for JSON logging."""
    # SanitizingProcessor must run AFTER StackInfoRenderer/format_exc_info so the
    # rendered tracebacks and exception strings those add are also scrubbed; it
    # therefore sits just before the final renderer.
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        SanitizingProcessor(),
    ]

    # Ship the (already-sanitized) event dict to Loki only when configured.
    loki_url = os.getenv("GRAFANA_CLOUD_LOKI_URL")
    if loki_url:
        processors.append(_loki_queue_processor)

    # Use JSON in production, pretty print in development
    env = os.getenv("ENV", "development")
    if env == "production":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer(colors=True))

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(20),  # INFO level
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )

    # Start Loki shipper if configured (consumes from the module-level log_queue
    # that _loki_queue_processor feeds).
    if loki_url:
        _start_loki_shipper()


def _start_loki_shipper():
    """Start background thread to ship logs to Grafana Cloud Loki."""
    import json
    import time

    import requests

    loki_url = os.getenv("GRAFANA_CLOUD_LOKI_URL")
    loki_user = os.getenv("GRAFANA_CLOUD_LOKI_USER")
    loki_api_key = os.getenv("GRAFANA_CLOUD_LOKI_API_KEY")
    env = os.getenv("ENV", "development")

    if not all([loki_url, loki_user, loki_api_key]):
        return

    # Consume from the module-level log_queue fed by _loki_queue_processor.
    def ship_logs():
        """Background thread that batches and ships logs to Loki."""
        batch = []
        last_send = time.time()

        while True:
            try:
                # Get log with timeout for periodic flushing
                try:
                    log_entry = log_queue.get(timeout=5)
                    batch.append(log_entry)
                except queue.Empty:
                    pass

                # Send batch if size threshold or time threshold reached
                if len(batch) >= 100 or (time.time() - last_send > 5 and batch):
                    _send_to_loki(batch, loki_url, loki_user, loki_api_key, env)
                    batch = []
                    last_send = time.time()

            except Exception:
                pass  # Don't crash the shipper thread

    def _send_to_loki(batch, url, user, api_key, env):
        """Send batch of logs to Loki."""
        if not batch:
            return

        streams = [
            {
                "stream": {
                    "app": "{{PROJECT_NAME}}",
                    "env": env,
                },
                "values": [[str(int(time.time() * 1e9)), json.dumps(entry)] for entry in batch],
            }
        ]

        try:
            requests.post(
                f"{url}/loki/api/v1/push",
                json={"streams": streams},
                auth=(user, api_key),
                timeout=5,
            )
        except Exception:
            pass  # Silent fail - don't break app for logging

    shipper_thread = threading.Thread(target=ship_logs, daemon=True)
    shipper_thread.start()
