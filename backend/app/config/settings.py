"""
Application configuration using Pydantic Settings.
"""

import json
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    env: str = "development"
    secret_key: str = "change-me-in-production"

    # Database
    database_url: str = "sqlite:///./app.db"
    test_database_url: str = "sqlite:///./test.db"

    # Redis
    redis_url: str | None = None

    # ==========================================================================
    # Authentication
    # ==========================================================================
    # Validated against the auth provider registry (the single source of truth)
    # rather than a hand-maintained Literal, so adding a provider is one edit.
    auth_provider: str = "none"

    @field_validator("auth_provider", mode="before")
    @classmethod
    def _validate_auth_provider(cls, v) -> str:
        from app.services.auth.registry import provider_names

        name = (v or "none").lower()
        allowed = set(provider_names()) | {"none"}
        if name not in allowed:
            raise ValueError(f"AUTH_PROVIDER must be one of {sorted(allowed)}; got {v!r}")
        return name

    # Supabase
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_jwt_secret: str | None = None

    # Firebase
    firebase_project_id: str | None = None
    firebase_service_account_path: str | None = None

    # Auth0
    auth0_domain: str | None = None
    auth0_audience: str | None = None
    auth0_client_id: str | None = None

    # Clerk
    clerk_publishable_key: str | None = None
    clerk_secret_key: str | None = None

    # AWS Cognito
    cognito_user_pool_id: str | None = None
    cognito_client_id: str | None = None
    cognito_region: str = "us-east-1"

    # ==========================================================================
    # CORS
    # ==========================================================================
    backend_cors_origins: list[str] = ["http://localhost:3000"]

    @field_validator("backend_cors_origins", "trusted_proxy_ips", mode="before")
    @classmethod
    def parse_str_list(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [item.strip() for item in v.split(",") if item.strip()]
        return v

    # ==========================================================================
    # Reverse proxy / client IP
    # Trust X-Forwarded-For / X-Real-IP only from these direct peers.
    # Use ["*"] only when every request reaches the app via a trusted proxy.
    # ==========================================================================
    trust_proxy_headers: bool = False
    trusted_proxy_ips: list[str] = []

    # ==========================================================================
    # Rate Limiting
    # ==========================================================================
    rate_limit_default: int = 100
    rate_limit_burst: int = 10

    # ==========================================================================
    # Validation
    # ==========================================================================
    validation_max_input_length: int = 2000

    # ==========================================================================
    # Observability
    # ==========================================================================
    # Sentry
    sentry_dsn: str | None = None

    # Bugsnag
    bugsnag_api_key: str | None = None

    # Rollbar
    rollbar_access_token: str | None = None

    # Grafana Cloud Loki
    grafana_cloud_loki_url: str | None = None
    grafana_cloud_loki_user: str | None = None
    grafana_cloud_loki_api_key: str | None = None

    # Datadog
    dd_api_key: str | None = None
    dd_site: str = "datadoghq.com"

    # OpenTelemetry
    otel_exporter_otlp_endpoint: str | None = None
    otel_exporter_otlp_headers: str | None = None

    # ==========================================================================
    # AI Providers
    # ==========================================================================
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None

    # ==========================================================================
    # File Storage
    # ==========================================================================
    # AWS S3
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_s3_bucket: str | None = None
    aws_region: str = "us-east-1"

    # Cloudflare R2
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    r2_bucket: str | None = None
    r2_endpoint: str | None = None

    # ==========================================================================
    # Push Notifications
    # ==========================================================================
    fcm_service_account_path: str | None = None
    onesignal_app_id: str | None = None
    onesignal_api_key: str | None = None

    # ==========================================================================
    # In-App Purchases / Entitlements (RevenueCat)
    # ==========================================================================
    iap_provider: Literal["revenuecat", "none"] = "none"
    iap_store: Literal["memory", "sqlalchemy"] = "memory"
    iap_entitlement_id: str = "pro"

    # RevenueCat
    revenuecat_webhook_auth_header: str | None = None
    revenuecat_rest_api_key: str | None = None
    revenuecat_rest_base_url: str = "https://api.revenuecat.com"
    revenuecat_rest_timeout_seconds: float = 5.0

    # ==========================================================================
    # Computed properties
    # ==========================================================================
    @property
    def is_production(self) -> bool:
        return self.env == "production"

    # ==========================================================================
    # Production safety checks
    # ==========================================================================
    @model_validator(mode="after")
    def _check_production_hardening(self) -> "Settings":
        """Fail fast on insecure production configuration. Dev is unaffected."""
        if self.env != "production":
            return self

        if not self.secret_key or self.secret_key == "change-me-in-production":
            raise ValueError(
                "SECRET_KEY must be set to a strong, unique value in production "
                "(the default placeholder is not allowed)."
            )

        # Trusting proxy headers from *any* peer lets clients spoof their IP,
        # defeating IP-based rate limiting / abuse controls.
        if self.trust_proxy_headers and "*" in self.trusted_proxy_ips:
            raise ValueError(
                "TRUSTED_PROXY_IPS may not contain '*' in production when "
                "TRUST_PROXY_HEADERS is enabled; list the proxy IPs/CIDRs explicitly."
            )

        return self

    @property
    def auth_enabled(self) -> bool:
        return self.auth_provider != "none"

    @property
    def iap_enabled(self) -> bool:
        return self.iap_provider != "none"


settings = Settings()
