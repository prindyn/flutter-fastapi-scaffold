"""
Clerk authentication provider.
"""

import base64
import os
from typing import Optional

import jwt
from jwt import PyJWKClient

from app.services.auth.base import AuthProvider, AuthUser, AuthenticationError


class ClerkAuthProvider(AuthProvider):
    """Clerk JWT authentication (RS256 only, verified against Clerk JWKS)."""

    def __init__(self):
        self.secret_key = os.getenv("CLERK_SECRET_KEY")
        self.publishable_key = os.getenv("CLERK_PUBLISHABLE_KEY")

        # Clerk session tokens are RS256, signed by the instance's JWKS. The
        # publishable key encodes the Frontend API domain we need to locate the
        # JWKS and to verify the issuer, so it is required - fail closed rather
        # than fall back to a weaker (and incorrect) HS256 secret path.
        if not self.publishable_key:
            raise ValueError(
                "CLERK_PUBLISHABLE_KEY is required to verify Clerk RS256 tokens"
            )

        # Format: pk_test_<base64> / pk_live_<base64> where the 3rd segment is a
        # base64-encoded Frontend API domain (e.g. "clerk.example.com$").
        parts = self.publishable_key.split("_")
        if len(parts) < 3 or not parts[2]:
            raise ValueError(
                "CLERK_PUBLISHABLE_KEY is required to verify Clerk RS256 tokens"
            )

        try:
            domain = base64.b64decode(parts[2] + "==").decode().rstrip("$")
        except Exception as exc:  # malformed key
            raise ValueError(
                "CLERK_PUBLISHABLE_KEY is required to verify Clerk RS256 tokens"
            ) from exc

        if not domain:
            raise ValueError(
                "CLERK_PUBLISHABLE_KEY is required to verify Clerk RS256 tokens"
            )

        self.jwks_domain = domain
        self.jwks_url = f"https://{domain}/.well-known/jwks.json"

        try:
            self.jwks_client = PyJWKClient(self.jwks_url)
        except Exception as exc:
            raise ValueError(
                "CLERK_PUBLISHABLE_KEY is required to verify Clerk RS256 tokens"
            ) from exc

    async def verify_token(self, token: str) -> AuthUser:
        """Verify Clerk JWT token."""
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=f"https://{self.jwks_domain}",
                leeway=30,
                options={"require": ["exp", "sub"]},
            )

            sub = payload.get("sub")
            if not sub:
                raise AuthenticationError("Token missing subject", "invalid_token")

            return AuthUser(
                id=sub,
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
