"""Baseline HTTP security headers (securityheaders.com A-grade defaults).

Always applied: ``X-Content-Type-Options``, ``X-Frame-Options``,
``X-XSS-Protection``, ``Referrer-Policy``. ``Strict-Transport-Security`` is
emitted only when ``production=True`` (it pins clients to HTTPS — disastrous
over a local-dev HTTP origin). ``Content-Security-Policy`` is opt-in: pass a
``csp`` string to apply it to HTML responses (optionally scoped to
``csp_path_prefixes``). Each header is set only when the handler hasn't already
supplied its own, so individual routes can opt into a stricter policy.
"""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_DEFAULT_HEADERS: tuple[tuple[str, str], ...] = (
    ("x-content-type-options", "nosniff"),
    ("x-frame-options", "DENY"),
    # Disable the legacy XSS auditor (OWASP guidance): the filter is removed from
    # modern browsers and "1; mode=block" can itself introduce vulnerabilities.
    # Rely on Content-Security-Policy instead.
    ("x-xss-protection", "0"),
    ("referrer-policy", "strict-origin-when-cross-origin"),
)

# 1 year, includeSubDomains. No `preload` until you commit to permanent
# HTTPS-only across every subdomain.
_HSTS_VALUE = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware:
    """Set baseline HTTP security headers on every response."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        production: bool = False,
        csp: str | None = None,
        csp_path_prefixes: tuple[str, ...] | None = None,
    ) -> None:
        self.app = app
        self.production = production
        self.csp = csp
        # None => apply CSP to all HTML responses; a tuple scopes it to paths.
        self.csp_path_prefixes = csp_path_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_path = str(scope.get("path") or "")

        async def wrapped_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _DEFAULT_HEADERS:
                    if name not in headers:
                        headers[name] = value
                if self.production and "strict-transport-security" not in headers:
                    headers["strict-transport-security"] = _HSTS_VALUE
                if self.csp and self._csp_applies(request_path, headers):
                    headers["content-security-policy"] = self.csp
            await send(message)

        await self.app(scope, receive, wrapped_send)

    def _csp_applies(self, path: str, headers: MutableHeaders) -> bool:
        if "content-security-policy" in headers:
            return False
        if not headers.get("content-type", "").startswith("text/html"):
            return False
        if self.csp_path_prefixes is None:
            return True
        return any(
            path == prefix or path.startswith(f"{prefix}/") for prefix in self.csp_path_prefixes
        )
