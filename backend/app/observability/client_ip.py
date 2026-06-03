"""Secure client-IP extraction behind a reverse proxy.

``X-Forwarded-For`` / ``X-Real-IP`` are only trusted when the direct peer is an
allow-listed proxy (``settings.trust_proxy_headers`` + ``trusted_proxy_ips``);
otherwise a client could spoof its IP by sending the header itself — a common
footgun for IP-based rate limiting and abuse controls.

Configure via env:
    TRUST_PROXY_HEADERS=true
    TRUSTED_PROXY_IPS=["10.0.0.1","10.0.0.2"]   # or ["*"] to trust any peer
"""

from __future__ import annotations

import ipaddress

from fastapi import Request

from app.config import settings


def _is_trusted_proxy(direct_ip: str | None) -> bool:
    if not settings.trust_proxy_headers or not direct_ip:
        return False
    trusted = settings.trusted_proxy_ips
    if "*" in trusted:
        return True

    try:
        peer = ipaddress.ip_address(direct_ip)
    except ValueError:
        peer = None

    for entry in trusted:
        # Support single IPs and CIDR ranges (e.g. "10.0.0.0/8"). ip_network with
        # strict=False accepts both a bare host and a network. Fall back to an
        # exact string match if the entry can't be parsed.
        if peer is not None:
            try:
                if peer in ipaddress.ip_network(entry, strict=False):
                    return True
                continue
            except ValueError:
                pass
        if entry == direct_ip:
            return True
    return False


def _leftmost_forwarded_ip(value: str | None) -> str | None:
    """Return the leftmost syntactically valid IP in an XFF-style header."""
    if not value:
        return None
    for part in value.split(","):
        candidate = part.strip()
        if not candidate:
            continue
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        return candidate
    return None


def get_client_ip(request: Request) -> str:
    """Resolve the client IP, trusting proxy headers only from allow-listed peers."""
    direct_ip = request.client.host if request.client else None
    if _is_trusted_proxy(direct_ip):
        # Leftmost XFF entry == original client. This assumes the trusted proxy
        # *appends* to X-Forwarded-For rather than replacing it (the standard,
        # correct behavior); a misconfigured proxy that overwrites the header
        # would let a client spoof the leftmost value.
        forwarded = _leftmost_forwarded_ip(request.headers.get("x-forwarded-for"))
        if forwarded:
            return forwarded
        real_ip = _leftmost_forwarded_ip(request.headers.get("x-real-ip"))
        if real_ip:
            return real_ip
    return direct_ip or "unknown"
