"""
Supabase authentication provider.
"""

import os
from typing import Optional

import jwt
from jwt import PyJWKClient

from app.services.auth.base import AuthProvider, AuthUser, AuthenticationError


class SupabaseAuthProvider(AuthProvider):
    """Supabase JWT authentication."""

    def __init__(self):
        self.jwt_secret = os.getenv("SUPABASE_JWT_SECRET")
        self.supabase_url = os.getenv("SUPABASE_URL")

        if not self.jwt_secret:
            raise ValueError("SUPABASE_JWT_SECRET is required for Supabase auth")

    async def verify_token(self, token: str) -> AuthUser:
        """Verify Supabase JWT token."""
        try:
            payload = jwt.decode(
                token,
                self.jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
                leeway=30,
                options={"require": ["exp", "sub"]},
            )

            sub = payload.get("sub")
            if not sub:
                raise AuthenticationError("Token missing subject", "invalid_token")

            return AuthUser(
                id=sub,
                email=payload.get("email"),
                email_verified=payload.get("email_confirmed_at") is not None,
                provider="supabase",
                raw_claims=payload,
            )

        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired", "token_expired")
        except jwt.InvalidTokenError as e:
            raise AuthenticationError(f"Invalid token: {e}", "invalid_token")

    async def get_user(self, user_id: str) -> Optional[AuthUser]:
        """Get user from Supabase (requires service role key)."""
        # For basic use, return None - implement with service role if needed
        return None
