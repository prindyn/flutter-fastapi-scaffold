"""
Authentication service abstraction.

Supports multiple auth providers: Supabase, Firebase, Auth0, Clerk, Cognito.
Configure via AUTH_PROVIDER environment variable.
"""

from app.services.auth.base import AuthProvider, AuthUser, get_auth_provider

__all__ = ["AuthProvider", "AuthUser", "get_auth_provider"]
