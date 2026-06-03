"""
AWS Cognito authentication provider.
"""

import os
from typing import Optional

import jwt
from jwt import PyJWKClient

from app.services.auth.base import AuthProvider, AuthUser, AuthenticationError


class CognitoAuthProvider(AuthProvider):
    """AWS Cognito JWT authentication."""

    def __init__(self):
        self.user_pool_id = os.getenv("COGNITO_USER_POOL_ID")
        self.client_id = os.getenv("COGNITO_CLIENT_ID")
        self.region = os.getenv("COGNITO_REGION", "us-east-1")

        if not self.user_pool_id:
            raise ValueError("COGNITO_USER_POOL_ID is required for Cognito auth")

        if not self.client_id:
            # Required so the audience is always verified - without it a token
            # minted for a different app client in the same pool would be accepted.
            raise ValueError("COGNITO_CLIENT_ID is required for Cognito auth")

        self.issuer = f"https://cognito-idp.{self.region}.amazonaws.com/{self.user_pool_id}"
        self.jwks_url = f"{self.issuer}/.well-known/jwks.json"
        self.jwks_client = PyJWKClient(self.jwks_url)

    async def verify_token(self, token: str) -> AuthUser:
        """Verify Cognito JWT token."""
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)

            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                leeway=30,
                options={"require": ["exp", "sub"]},
            )

            # Only ID tokens are accepted: they are the identity tokens and
            # carry the user's email/profile. Access tokens are for API
            # authorization, do not carry email, and must be rejected here.
            token_use = payload.get("token_use")
            if token_use != "id":
                raise AuthenticationError("Invalid token_use claim", "invalid_token")

            # For ID tokens the app client id is in 'aud'.
            if payload.get("aud") != self.client_id:
                raise AuthenticationError("Invalid audience", "invalid_token")

            sub = payload.get("sub")
            if not sub:
                raise AuthenticationError("Token missing subject", "invalid_token")

            return AuthUser(
                id=sub,
                email=payload.get("email"),
                name=payload.get("name") or payload.get("cognito:username"),
                email_verified=payload.get("email_verified", False),
                provider="cognito",
                raw_claims=payload,
            )

        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired", "token_expired")
        except jwt.InvalidTokenError as e:
            raise AuthenticationError(f"Invalid token: {e}", "invalid_token")

    async def get_user(self, user_id: str) -> Optional[AuthUser]:
        """Get user from Cognito."""
        # Implement using boto3 if needed
        return None
