"""
Structured JSON logging with structlog.

Optionally ships logs to Grafana Cloud Loki via HTTP.
"""

import os
import sys
import queue
import threading
from typing import Any

import structlog
from structlog.typing import EventDict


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


class SanitizingProcessor:
    """Redacts sensitive fields from log entries."""

    def __call__(
        self, logger: Any, method_name: str, event_dict: EventDict
    ) -> EventDict:
        for key in list(event_dict.keys()):
            if any(sensitive in key.lower() for sensitive in SENSITIVE_FIELDS):
                event_dict[key] = "[REDACTED]"
        return event_dict


def configure_logging():
    """Configure structlog for JSON logging."""
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        SanitizingProcessor(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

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

    # Start Loki shipper if configured
    loki_url = os.getenv("GRAFANA_CLOUD_LOKI_URL")
    if loki_url:
        _start_loki_shipper()


def _start_loki_shipper():
    """Start background thread to ship logs to Grafana Cloud Loki."""
    import requests
    import json
    import time

    loki_url = os.getenv("GRAFANA_CLOUD_LOKI_URL")
    loki_user = os.getenv("GRAFANA_CLOUD_LOKI_USER")
    loki_api_key = os.getenv("GRAFANA_CLOUD_LOKI_API_KEY")
    env = os.getenv("ENV", "development")

    if not all([loki_url, loki_user, loki_api_key]):
        return

    log_queue: queue.Queue = queue.Queue(maxsize=10000)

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
