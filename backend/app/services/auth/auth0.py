"""
Auth0 authentication provider.
"""

import os
from typing import Optional

import jwt
from jwt import PyJWKClient

from app.services.auth.base import AuthProvider, AuthUser, AuthenticationError


class Auth0Provider(AuthProvider):
    """Auth0 JWT authentication."""

    def __init__(self):
        self.domain = os.getenv("AUTH0_DOMAIN")
        self.audience = os.getenv("AUTH0_AUDIENCE")

        if not self.domain:
            raise ValueError("AUTH0_DOMAIN is required for Auth0 auth")

        self.issuer = f"https://{self.domain}/"
        self.jwks_url = f"https://{self.domain}/.well-known/jwks.json"
        self.jwks_client = PyJWKClient(self.jwks_url)

    async def verify_token(self, token: str) -> AuthUser:
        """Verify Auth0 JWT token."""
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)

            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                leeway=30,
                options={"require": ["exp", "sub"]},
            )

            # Auth0 uses 'sub' for user ID
            sub = payload.get("sub")
            if not sub:
                raise AuthenticationError("Token missing subject", "invalid_token")

            return AuthUser(
                id=sub,
                email=payload.get("email"),
                name=payload.get("name"),
                picture=payload.get("picture"),
                email_verified=payload.get("email_verified", False),
                provider="auth0",
                raw_claims=payload,
            )

        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired", "token_expired")
        except jwt.InvalidTokenError as e:
            raise AuthenticationError(f"Invalid token: {e}", "invalid_token")

    async def get_user(self, user_id: str) -> Optional[AuthUser]:
        """Get user from Auth0 Management API."""
        # Requires Management API token - implement if needed
        return None
