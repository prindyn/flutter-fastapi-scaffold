"""
Auth provider registry — the single source of truth for which auth providers
exist and what each one needs.

Adding a provider is a one-place edit here: register its lazy loader and the env
vars its adapter requires. The settings validator, the ``_build_auth_provider``
factory, the scaffold's provider check, and the auth tests all derive from this
map rather than re-listing the providers themselves.

Kept deliberately shallow: an entry only dispatches (a lazy import) and lists
required env vars. Per-provider verification logic — issuer/JWKS-URL derivation,
claim-field handling — stays in each adapter, because the five providers differ
too much (HS256 symmetric secret, Admin SDK, RS256+JWKS) to model as data here
without leaking. The ``none`` sentinel is *not* a registry entry; it is handled
by the factory.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.auth.base import AuthProvider


@dataclass(frozen=True)
class ProviderEntry:
    """One auth provider's registry record.

    Attributes:
        load: A thunk that imports and returns the provider class. Lazy so a
            deployment only imports the SDK for the provider it actually uses
            (e.g. a Supabase deployment never imports ``firebase_admin``).
        requires: Env vars whose absence makes the adapter fail to construct.
            Used by the startup coherence check to fail fast at boot.
    """

    load: "Callable[[], type[AuthProvider]]"
    requires: tuple[str, ...] = ()


def _supabase() -> "type[AuthProvider]":
    from app.services.auth.supabase import SupabaseAuthProvider

    return SupabaseAuthProvider


def _firebase() -> "type[AuthProvider]":
    from app.services.auth.firebase import FirebaseAuthProvider

    return FirebaseAuthProvider


def _auth0() -> "type[AuthProvider]":
    from app.services.auth.auth0 import Auth0Provider

    return Auth0Provider


def _clerk() -> "type[AuthProvider]":
    from app.services.auth.clerk import ClerkAuthProvider

    return ClerkAuthProvider


def _cognito() -> "type[AuthProvider]":
    from app.services.auth.cognito import CognitoAuthProvider

    return CognitoAuthProvider


# The one place the provider list lives. Add a provider by adding an entry.
PROVIDERS: dict[str, ProviderEntry] = {
    "supabase": ProviderEntry(_supabase, ("SUPABASE_JWT_SECRET",)),
    "firebase": ProviderEntry(_firebase, ("FIREBASE_PROJECT_ID",)),
    "auth0": ProviderEntry(_auth0, ("AUTH0_DOMAIN",)),
    "clerk": ProviderEntry(_clerk, ("CLERK_PUBLISHABLE_KEY",)),
    "cognito": ProviderEntry(_cognito, ("COGNITO_USER_POOL_ID", "COGNITO_CLIENT_ID")),
}


def provider_names() -> tuple[str, ...]:
    """All registered real provider names (excludes the ``none`` sentinel)."""
    return tuple(PROVIDERS)
