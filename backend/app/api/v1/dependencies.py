"""
FastAPI dependencies for authentication and common patterns.
"""

from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services.auth import AuthUser, get_auth_provider
from app.services.auth.base import AuthenticationError

# Bearer token security scheme
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[AuthUser]:
    """
    Get the current authenticated user from the JWT token.

    Returns None if:
    - No auth provider is configured
    - No token is provided

    Raises HTTPException if:
    - Token is invalid or expired
    """
    auth_provider = get_auth_provider()

    # No auth configured - return None
    if auth_provider is None:
        return None

    # No token provided
    if credentials is None:
        return None

    try:
        user = await auth_provider.verify_token(credentials.credentials)
        return user
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_auth(
    user: Optional[AuthUser] = Depends(get_current_user),
) -> AuthUser:
    """
    Require authentication for an endpoint.

    Use this dependency when the endpoint requires a logged-in user.
    """
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_verified_email(
    user: AuthUser = Depends(require_auth),
) -> AuthUser:
    """
    Require a verified email address.
    """
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required",
        )
    return user
