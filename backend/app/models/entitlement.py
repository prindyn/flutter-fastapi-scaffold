"""
SQLAlchemy models for the in-app purchases / entitlements feature.

This is the scaffold's first persistence layer. It is only imported by the
``sqlalchemy`` entitlement store (``IAP_STORE=sqlalchemy``); the default
in-memory store needs no database. Generate a migration with Alembic before
deploying with the SQLAlchemy store.
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class EntitlementRecord(Base):
    """Current entitlement for a canonical user - the source of truth."""

    __tablename__ = "entitlements"
    __table_args__ = (UniqueConstraint("user_id", "entitlement_id", name="uq_user_entitlement"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(255), index=True)
    entitlement_id: Mapped[str] = mapped_column(String(255), default="pro")
    state: Mapped[str] = mapped_column(String(32), default="none")
    product_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    store: Mapped[str | None] = mapped_column(String(32), nullable=True)
    will_renew: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latest_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_event_ts_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProcessedEventRecord(Base):
    """Idempotency ledger - one row per processed provider event id."""

    __tablename__ = "purchase_processed_events"

    event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserAliasRecord(Base):
    """Maps every provider id (aliases) to one canonical backend user id."""

    __tablename__ = "purchase_user_aliases"

    user_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    canonical_user_id: Mapped[str] = mapped_column(String(255), index=True)
