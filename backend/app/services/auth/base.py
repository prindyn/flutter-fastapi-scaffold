"""
Base authentication provider abstraction.
"""

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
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
    raw_claims: dict = None

    def __post_init__(self):
        if self.raw_claims is None:
            self.raw_claims = {}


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


def get_auth_provider() -> Optional[AuthProvider]:
    """
    Get the configured authentication provider.

    Returns None if auth is disabled.
    """
    provider_name = os.getenv("AUTH_PROVIDER", "none").lower()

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
