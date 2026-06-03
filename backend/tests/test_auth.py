"""
Unit tests for the auth layer hardening.

Tokens are minted locally with PyJWT so no IdP network call is required. For
RS256 providers (Clerk/Cognito) we monkeypatch the JWKS signing-key lookup or
test config/derivation directly. Coroutines are driven with ``asyncio.run`` so
no async pytest plugin/config is required.
"""

import asyncio
import base64
import time

import jwt
import pytest

from app.services.auth.base import AuthenticationError


def _run(coro):
    """Run a coroutine to completion."""
    return asyncio.run(coro)


# --------------------------------------------------------------------------- #
# Supabase (HS256)
# --------------------------------------------------------------------------- #

SUPABASE_SECRET = "test-supabase-secret-that-is-at-least-32-bytes-long"


def _supabase_provider(monkeypatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SUPABASE_SECRET)
    from app.services.auth.supabase import SupabaseAuthProvider

    return SupabaseAuthProvider()


def _supabase_token(claims):
    return jwt.encode(claims, SUPABASE_SECRET, algorithm="HS256")


def test_supabase_rejects_token_without_exp(monkeypatch):
    provider = _supabase_provider(monkeypatch)
    # No 'exp' -> never-expiring token must be rejected.
    token = _supabase_token({"sub": "user-1", "aud": "authenticated"})
    with pytest.raises(AuthenticationError):
        _run(provider.verify_token(token))


def test_supabase_rejects_missing_sub(monkeypatch):
    provider = _supabase_provider(monkeypatch)
    token = _supabase_token({"aud": "authenticated", "exp": int(time.time()) + 3600})
    with pytest.raises(AuthenticationError):
        _run(provider.verify_token(token))


def test_supabase_rejects_empty_sub(monkeypatch):
    provider = _supabase_provider(monkeypatch)
    token = _supabase_token(
        {"sub": "", "aud": "authenticated", "exp": int(time.time()) + 3600}
    )
    with pytest.raises(AuthenticationError):
        _run(provider.verify_token(token))


def test_supabase_accepts_valid_token(monkeypatch):
    provider = _supabase_provider(monkeypatch)
    token = _supabase_token(
        {
            "sub": "user-123",
            "aud": "authenticated",
            "email": "a@b.com",
            "exp": int(time.time()) + 3600,
        }
    )
    user = _run(provider.verify_token(token))
    assert user.id == "user-123"
    assert user.email == "a@b.com"
    assert user.provider == "supabase"


# --------------------------------------------------------------------------- #
# Cognito
# --------------------------------------------------------------------------- #


def _set_cognito_env(monkeypatch, with_client_id=True):
    monkeypatch.setenv("COGNITO_USER_POOL_ID", "pool-1")
    monkeypatch.setenv("COGNITO_REGION", "us-east-1")
    if with_client_id:
        monkeypatch.setenv("COGNITO_CLIENT_ID", "client-1")
    else:
        monkeypatch.delenv("COGNITO_CLIENT_ID", raising=False)


def test_cognito_requires_client_id(monkeypatch):
    _set_cognito_env(monkeypatch, with_client_id=False)
    from app.services.auth.cognito import CognitoAuthProvider

    with pytest.raises(ValueError):
        CognitoAuthProvider()


class _FakeKey:
    key = "fake"


def test_cognito_rejects_access_token(monkeypatch):
    _set_cognito_env(monkeypatch, with_client_id=True)
    from app.services.auth.cognito import CognitoAuthProvider

    provider = CognitoAuthProvider()
    token_claims = {
        "sub": "user-1",
        "token_use": "access",  # access tokens must be rejected (id-only)
        "client_id": "client-1",
        "iss": provider.issuer,
        "exp": int(time.time()) + 3600,
    }

    monkeypatch.setattr(
        provider.jwks_client, "get_signing_key_from_jwt", lambda _t: _FakeKey()
    )
    import app.services.auth.cognito as cognito_mod

    monkeypatch.setattr(cognito_mod.jwt, "decode", lambda *a, **k: token_claims)

    with pytest.raises(AuthenticationError):
        _run(provider.verify_token("ignored"))


def test_cognito_accepts_id_token(monkeypatch):
    _set_cognito_env(monkeypatch, with_client_id=True)
    from app.services.auth.cognito import CognitoAuthProvider

    provider = CognitoAuthProvider()
    token_claims = {
        "sub": "user-9",
        "token_use": "id",
        "aud": "client-1",
        "email": "x@y.com",
        "iss": provider.issuer,
        "exp": int(time.time()) + 3600,
    }

    monkeypatch.setattr(
        provider.jwks_client, "get_signing_key_from_jwt", lambda _t: _FakeKey()
    )
    import app.services.auth.cognito as cognito_mod

    monkeypatch.setattr(cognito_mod.jwt, "decode", lambda *a, **k: token_claims)

    user = _run(provider.verify_token("ignored"))
    assert user.id == "user-9"
    assert user.email == "x@y.com"


# --------------------------------------------------------------------------- #
# Clerk
# --------------------------------------------------------------------------- #


def _clerk_publishable_key(domain="clerk.example.com$"):
    b64 = base64.b64encode(domain.encode()).decode().rstrip("=")
    return f"pk_test_{b64}"


def test_clerk_requires_publishable_key(monkeypatch):
    monkeypatch.delenv("CLERK_PUBLISHABLE_KEY", raising=False)
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_x")
    from app.services.auth.clerk import ClerkAuthProvider

    with pytest.raises(ValueError):
        ClerkAuthProvider()


def test_clerk_derives_jwks_url_from_base64_domain(monkeypatch):
    monkeypatch.setenv("CLERK_PUBLISHABLE_KEY", _clerk_publishable_key())
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_x")
    from app.services.auth.clerk import ClerkAuthProvider

    provider = ClerkAuthProvider()
    assert provider.jwks_domain == "clerk.example.com"
    assert provider.jwks_url == "https://clerk.example.com/.well-known/jwks.json"


# --------------------------------------------------------------------------- #
# dependencies: falsy user.id -> 401
# --------------------------------------------------------------------------- #


def test_get_current_user_rejects_falsy_id(monkeypatch):
    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials

    import app.api.v1.dependencies as deps
    from app.services.auth.base import AuthProvider, AuthUser

    class _FakeProvider(AuthProvider):
        async def verify_token(self, token):
            return AuthUser(id="", provider="fake")

        async def get_user(self, user_id):
            return None

    monkeypatch.setattr(deps, "get_auth_provider", lambda: _FakeProvider())

    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="tok")
    with pytest.raises(HTTPException) as exc:
        _run(deps.get_current_user(credentials=creds))
    assert exc.value.status_code == 401


# --------------------------------------------------------------------------- #
# base.py: raw_claims default + provider caching
# --------------------------------------------------------------------------- #


def test_auth_user_raw_claims_default_is_independent():
    from app.services.auth.base import AuthUser

    a = AuthUser(id="1")
    b = AuthUser(id="2")
    a.raw_claims["k"] = "v"
    assert b.raw_claims == {}  # no shared mutable default


def test_get_auth_provider_is_cached(monkeypatch):
    import app.services.auth.base as base

    base._reset_auth_provider()
    monkeypatch.setenv("AUTH_PROVIDER", "supabase")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SUPABASE_SECRET)

    p1 = base.get_auth_provider()
    p2 = base.get_auth_provider()
    assert p1 is p2  # same instance reused across calls
    base._reset_auth_provider()


# --------------------------------------------------------------------------- #
# registry: the single source of truth for the provider list
# --------------------------------------------------------------------------- #


def test_registry_lists_the_known_providers():
    from app.services.auth.registry import provider_names

    assert set(provider_names()) == {
        "supabase",
        "firebase",
        "auth0",
        "clerk",
        "cognito",
    }


def test_registry_entries_declare_required_env_vars():
    from app.services.auth.registry import PROVIDERS

    # Every entry lists at least one required env var (the coherence gate / #4
    # relies on this), and they match each adapter's fail-to-construct vars.
    assert PROVIDERS["supabase"].requires == ("SUPABASE_JWT_SECRET",)
    assert PROVIDERS["cognito"].requires == (
        "COGNITO_USER_POOL_ID",
        "COGNITO_CLIENT_ID",
    )
    assert all(entry.requires for entry in PROVIDERS.values())


@pytest.mark.parametrize(
    "name,expected_class",
    [
        ("supabase", "SupabaseAuthProvider"),
        ("firebase", "FirebaseAuthProvider"),
        ("auth0", "Auth0Provider"),
        ("clerk", "ClerkAuthProvider"),
        ("cognito", "CognitoAuthProvider"),
    ],
)
def test_registry_load_returns_the_adapter_class(name, expected_class):
    # load() lazily imports and returns the class — exercised without
    # constructing, so providers needing real SDKs/creds (Firebase) are covered.
    from app.services.auth.base import AuthProvider
    from app.services.auth.registry import PROVIDERS

    cls = PROVIDERS[name].load()
    assert cls.__name__ == expected_class
    assert issubclass(cls, AuthProvider)


def test_build_auth_provider_unknown_raises():
    from app.services.auth.base import _build_auth_provider

    with pytest.raises(ValueError):
        _build_auth_provider("okta")


@pytest.mark.parametrize("disabled", ["none", ""])
def test_build_auth_provider_none_is_sentinel(disabled):
    from app.services.auth.base import _build_auth_provider

    assert _build_auth_provider(disabled) is None


# --------------------------------------------------------------------------- #
# settings: auth_provider validated against the registry, not a Literal
# --------------------------------------------------------------------------- #


def test_settings_accepts_registered_provider():
    from app.config.settings import Settings

    assert Settings(auth_provider="cognito").auth_provider == "cognito"


def test_settings_lowercases_provider():
    from app.config.settings import Settings

    assert Settings(auth_provider="SUPABASE").auth_provider == "supabase"


def test_settings_rejects_unknown_provider():
    from pydantic import ValidationError

    from app.config.settings import Settings

    with pytest.raises(ValidationError):
        Settings(auth_provider="okta")
