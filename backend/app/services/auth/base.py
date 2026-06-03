"""
Base authentication provider abstraction.
"""

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AuthUser:
    """Authenticated user information."""

    id: str
    email: Optional[str] = None
    name: Optional[str] = None
    picture: Optional[str] = None
    email_verified: bool = False
    provider: str = "unknown"
    # Sensitive: the full set of verified token claims. For server-side use
    # only - must NOT be returned to clients (may contain provider internals,
    # session ids, etc.).
    raw_claims: dict = field(default_factory=dict)


class AuthProvider(ABC):
    """Base class for authentication providers."""

    @abstractmethod
    async def verify_token(self, token: str) -> AuthUser:
        """
        Verify a JWT token and return the authenticated user.

        Raises:
            AuthenticationError: If token is invalid or expired.
        """
        pass

    @abstractmethod
    async def get_user(self, user_id: str) -> Optional[AuthUser]:
        """Get user by ID from the auth provider."""
        pass


class AuthenticationError(Exception):
    """Authentication failed."""

    def __init__(self, message: str = "Authentication failed", code: str = "auth_error"):
        self.message = message
        self.code = code
        super().__init__(message)


# Cached provider singleton. Building a provider constructs a PyJWKClient
# (and its in-process JWKS cache); rebuilding it per request would defeat that
# cache and add a JWKS round-trip to every authenticated call. We cache by the
# resolved AUTH_PROVIDER value so a changed env (mainly in tests) rebuilds.
_provider_cache: tuple[str, Optional[AuthProvider]] | None = None


def _build_auth_provider(provider_name: str) -> Optional[AuthProvider]:
    if provider_name == "none" or not provider_name:
        return None

    if provider_name == "supabase":
        from app.services.auth.supabase import SupabaseAuthProvider

        return SupabaseAuthProvider()

    elif provider_name == "firebase":
        from app.services.auth.firebase import FirebaseAuthProvider

        return FirebaseAuthProvider()

    elif provider_name == "auth0":
        from app.services.auth.auth0 import Auth0Provider

        return Auth0Provider()

    elif provider_name == "clerk":
        from app.services.auth.clerk import ClerkAuthProvider

        return ClerkAuthProvider()

    elif provider_name == "cognito":
        from app.services.auth.cognito import CognitoAuthProvider

        return CognitoAuthProvider()

    else:
        raise ValueError(f"Unknown auth provider: {provider_name}")


def get_auth_provider() -> Optional[AuthProvider]:
    """
    Get the configured authentication provider (cached as a singleton).

    Returns None if auth is disabled.
    """
    global _provider_cache
    provider_name = os.getenv("AUTH_PROVIDER", "none").lower()

    if _provider_cache is not None and _provider_cache[0] == provider_name:
        return _provider_cache[1]

    provider = _build_auth_provider(provider_name)
    _provider_cache = (provider_name, provider)
    return provider


def _reset_auth_provider() -> None:
    """Clear the cached provider. Intended for tests."""
    global _provider_cache
    _provider_cache = None
