"""
Clerk authentication provider.
"""

import os
from typing import Optional

import jwt
from jwt import PyJWKClient

from app.services.auth.base import AuthProvider, AuthUser, AuthenticationError


class ClerkAuthProvider(AuthProvider):
    """Clerk JWT authentication."""

    def __init__(self):
        self.secret_key = os.getenv("CLERK_SECRET_KEY")
        self.publishable_key = os.getenv("CLERK_PUBLISHABLE_KEY")

        if not self.secret_key:
            raise ValueError("CLERK_SECRET_KEY is required for Clerk auth")

        # Extract instance ID from publishable key for JWKS URL
        # Format: pk_test_xxx or pk_live_xxx
        if self.publishable_key:
            parts = self.publishable_key.split("_")
            if len(parts) >= 3:
                instance_id = parts[2]
                self.jwks_url = f"https://{instance_id}.clerk.accounts.dev/.well-known/jwks.json"
                self.jwks_client = PyJWKClient(self.jwks_url)
            else:
                self.jwks_client = None
        else:
            self.jwks_client = None

    async def verify_token(self, token: str) -> AuthUser:
        """Verify Clerk JWT token."""
        try:
            if self.jwks_client:
                signing_key = self.jwks_client.get_signing_key_from_jwt(token)
                payload = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256"],
                )
            else:
                # Fallback to secret key verification
                payload = jwt.decode(
                    token,
                    self.secret_key,
                    algorithms=["HS256"],
                )

            return AuthUser(
                id=payload.get("sub"),
                email=payload.get("email"),
                name=payload.get("name"),
                picture=payload.get("image_url"),
                email_verified=payload.get("email_verified", False),
                provider="clerk",
                raw_claims=payload,
            )

        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired", "token_expired")
        except jwt.InvalidTokenError as e:
            raise AuthenticationError(f"Invalid token: {e}", "invalid_token")

    async def get_user(self, user_id: str) -> Optional[AuthUser]:
        """Get user from Clerk API."""
        # Implement using Clerk Backend API if needed
        return None
