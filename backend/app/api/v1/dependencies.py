"""
FastAPI dependencies for authentication and common patterns.
"""

from collections.abc import Callable, Coroutine
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services.auth import AuthUser, get_auth_provider
from app.services.auth.base import AuthenticationError
from app.services.purchases import get_entitlement_store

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
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Defense in depth: a signed-but-malformed token could yield a falsy id,
    # which would otherwise key entitlement/data lookups by None.
    if not user.id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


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


def require_entitlement(
    entitlement_id: str = "pro",
) -> Callable[[AuthUser], Coroutine[None, None, AuthUser]]:
    """
    Require an active entitlement for an endpoint (server-authoritative gate).

    Reads the stored entitlement - the source of truth synced from purchase
    webhooks - never the client SDK. Usage::

        @router.get("/premium", dependencies=[Depends(require_entitlement("pro"))])
        async def premium(): ...
    """

    async def _dependency(user: AuthUser = Depends(require_auth)) -> AuthUser:
        if not user.id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        store = get_entitlement_store()
        entitlement = await run_in_threadpool(store.get_entitlement, user.id, entitlement_id)
        if not entitlement.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"message": "Subscription required", "code": "entitlement_required"},
            )
        return user

    return _dependency
