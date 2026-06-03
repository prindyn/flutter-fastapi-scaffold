"""Shared service-layer error types."""

from __future__ import annotations


class SafeUserError(ValueError):
    """A ValueError whose message is safe to surface verbatim to API clients.

    Use this for input-validation messages intentionally written for end-users
    (e.g. "Email is required"). The HTTP layer may pass ``str(exc)`` through
    unchanged. Plain ``ValueError``s raised from internal layers should be
    sanitized before reaching the wire.
    """
