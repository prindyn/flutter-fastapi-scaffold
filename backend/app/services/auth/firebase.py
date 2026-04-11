"""
Firebase authentication provider.
"""

import os
from typing import Optional

from app.services.auth.base import AuthProvider, AuthUser, AuthenticationError


class FirebaseAuthProvider(AuthProvider):
    """Firebase JWT authentication."""

    def __init__(self):
        self.project_id = os.getenv("FIREBASE_PROJECT_ID")

        if not self.project_id:
            raise ValueError("FIREBASE_PROJECT_ID is required for Firebase auth")

        # Initialize Firebase Admin SDK
        try:
            import firebase_admin
            from firebase_admin import credentials

            if not firebase_admin._apps:
                # Try to use application default credentials or service account
                service_account = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")
                if service_account:
                    cred = credentials.Certificate(service_account)
                else:
                    cred = credentials.ApplicationDefault()

                firebase_admin.initialize_app(cred)

        except ImportError:
            raise ImportError(
                "firebase-admin is required for Firebase auth. "
                "Install with: pip install firebase-admin"
            )

    async def verify_token(self, token: str) -> AuthUser:
        """Verify Firebase ID token."""
        try:
            from firebase_admin import auth

            decoded_token = auth.verify_id_token(token)

            return AuthUser(
                id=decoded_token["uid"],
                email=decoded_token.get("email"),
                name=decoded_token.get("name"),
                picture=decoded_token.get("picture"),
                email_verified=decoded_token.get("email_verified", False),
                provider="firebase",
                raw_claims=decoded_token,
            )

        except Exception as e:
            raise AuthenticationError(f"Firebase auth failed: {e}", "invalid_token")

    async def get_user(self, user_id: str) -> Optional[AuthUser]:
        """Get user from Firebase."""
        try:
            from firebase_admin import auth

            user = auth.get_user(user_id)
            return AuthUser(
                id=user.uid,
                email=user.email,
                name=user.display_name,
                picture=user.photo_url,
                email_verified=user.email_verified,
                provider="firebase",
            )
        except Exception:
            return None
