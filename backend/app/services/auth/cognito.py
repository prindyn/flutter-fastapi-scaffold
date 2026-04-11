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
            )

            # Validate token_use claim
            token_use = payload.get("token_use")
            if token_use not in ["id", "access"]:
                raise AuthenticationError("Invalid token_use claim", "invalid_token")

            # For ID tokens, client_id is in 'aud'; for access tokens, it's in 'client_id'
            if self.client_id:
                if token_use == "id" and payload.get("aud") != self.client_id:
                    raise AuthenticationError("Invalid audience", "invalid_token")
                if token_use == "access" and payload.get("client_id") != self.client_id:
                    raise AuthenticationError("Invalid client_id", "invalid_token")

            return AuthUser(
                id=payload.get("sub"),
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
