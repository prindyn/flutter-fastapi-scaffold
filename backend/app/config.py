"""
Application configuration using Pydantic Settings.
"""

import json
from typing import List, Literal, Optional
from pydantic import field_validator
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
    redis_url: Optional[str] = None

    # ==========================================================================
    # Authentication
    # ==========================================================================
    auth_provider: Literal["supabase", "firebase", "auth0", "clerk", "cognito", "none"] = "none"

    # Supabase
    supabase_url: Optional[str] = None
    supabase_anon_key: Optional[str] = None
    supabase_jwt_secret: Optional[str] = None

    # Firebase
    firebase_project_id: Optional[str] = None
    firebase_service_account_path: Optional[str] = None

    # Auth0
    auth0_domain: Optional[str] = None
    auth0_audience: Optional[str] = None
    auth0_client_id: Optional[str] = None

    # Clerk
    clerk_publishable_key: Optional[str] = None
    clerk_secret_key: Optional[str] = None

    # AWS Cognito
    cognito_user_pool_id: Optional[str] = None
    cognito_client_id: Optional[str] = None
    cognito_region: str = "us-east-1"

    # ==========================================================================
    # CORS
    # ==========================================================================
    backend_cors_origins: List[str] = ["http://localhost:3000"]

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [origin.strip() for origin in v.split(",")]
        return v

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
    sentry_dsn: Optional[str] = None

    # Bugsnag
    bugsnag_api_key: Optional[str] = None

    # Rollbar
    rollbar_access_token: Optional[str] = None

    # Grafana Cloud Loki
    grafana_cloud_loki_url: Optional[str] = None
    grafana_cloud_loki_user: Optional[str] = None
    grafana_cloud_loki_api_key: Optional[str] = None

    # Datadog
    dd_api_key: Optional[str] = None
    dd_site: str = "datadoghq.com"

    # OpenTelemetry
    otel_exporter_otlp_endpoint: Optional[str] = None
    otel_exporter_otlp_headers: Optional[str] = None

    # ==========================================================================
    # AI Providers
    # ==========================================================================
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    google_api_key: Optional[str] = None

    # ==========================================================================
    # File Storage
    # ==========================================================================
    # AWS S3
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    aws_s3_bucket: Optional[str] = None
    aws_region: str = "us-east-1"

    # Cloudflare R2
    r2_access_key_id: Optional[str] = None
    r2_secret_access_key: Optional[str] = None
    r2_bucket: Optional[str] = None
    r2_endpoint: Optional[str] = None

    # ==========================================================================
    # Push Notifications
    # ==========================================================================
    fcm_service_account_path: Optional[str] = None
    onesignal_app_id: Optional[str] = None
    onesignal_api_key: Optional[str] = None

    # ==========================================================================
    # Computed properties
    # ==========================================================================
    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def auth_enabled(self) -> bool:
        return self.auth_provider != "none"


settings = Settings()
