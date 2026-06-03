"""
Entitlement stores.

``InMemoryEntitlementStore`` is the zero-config default - process-local, not
durable, ideal for development and tests. ``SqlAlchemyEntitlementStore`` is the
durable, production choice (``IAP_STORE=sqlalchemy``), backed by ``DATABASE_URL``.

Both implement the same resolution rules:
  * every provider id (app_user_id / original / aliases) maps to one canonical
    user, so aliasing never splits an entitlement;
  * events are applied at-most-once (dedupe on event id);
  * stale (out-of-order) events are dropped via ``event_timestamp_ms``.
"""

import threading
from datetime import UTC, datetime

from app.services.purchases.base import (
    Entitlement,
    EntitlementState,
    EntitlementStore,
    WebhookEvent,
)


def _now() -> datetime:
    return datetime.now(UTC)


class InMemoryEntitlementStore(EntitlementStore):
    """Thread-safe, process-local entitlement store."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entitlements: dict[str, dict[str, Entitlement]] = {}
        self._processed_events: set[str] = set()
        self._aliases: dict[str, str] = {}
        self._last_event_ts: dict[str, int] = {}

    def _canonical(self, user_id: str) -> str:
        return self._aliases.get(user_id, user_id)

    def link_user_ids(self, user_ids: list[str]) -> None:
        if not user_ids:
            return
        with self._lock:
            self._link_locked(user_ids)

    def _link_locked(self, user_ids: list[str]) -> str:
        canonical = next(
            (self._aliases[uid] for uid in user_ids if uid in self._aliases),
            user_ids[0],
        )
        for uid in user_ids:
            self._aliases[uid] = canonical
        return canonical

    def get_entitlement(self, user_id: str, entitlement_id: str = "pro") -> Entitlement:
        with self._lock:
            canonical = self._canonical(user_id)
            existing = self._entitlements.get(canonical, {}).get(entitlement_id)
            if existing is not None:
                return existing
            return Entitlement(
                user_id=canonical,
                entitlement_id=entitlement_id,
                state=EntitlementState.NONE,
            )

    def apply_event(self, event: WebhookEvent) -> tuple[Entitlement, bool]:
        with self._lock:
            if event.event_id in self._processed_events:
                return self._current_or_none(event), False
            self._processed_events.add(event.event_id)

            if not event.user_ids:
                return self._current_or_none(event), False

            canonical = self._link_locked(event.user_ids)
            ts_key = f"{canonical}:{event.entitlement_id}"
            if event.event_timestamp_ms is not None:
                last = self._last_event_ts.get(ts_key)
                if last is not None and event.event_timestamp_ms < last:
                    return self._current_or_none(event, canonical), False
                self._last_event_ts[ts_key] = event.event_timestamp_ms

            entitlement = Entitlement(
                user_id=canonical,
                entitlement_id=event.entitlement_id,
                state=event.state,
                product_id=event.product_id,
                store=event.store,
                will_renew=event.will_renew,
                expires_at=event.expires_at,
                latest_event_id=event.event_id,
                updated_at=_now(),
            )
            self._entitlements.setdefault(canonical, {})[event.entitlement_id] = entitlement
            return entitlement, True

    def _current_or_none(self, event: WebhookEvent, canonical: str | None = None) -> Entitlement:
        canonical = canonical or (
            self._canonical(event.user_ids[0]) if event.user_ids else "unknown"
        )
        existing = self._entitlements.get(canonical, {}).get(event.entitlement_id)
        if existing is not None:
            return existing
        return Entitlement(
            user_id=canonical,
            entitlement_id=event.entitlement_id,
            state=EntitlementState.NONE,
        )


class SqlAlchemyEntitlementStore(EntitlementStore):
    """Durable entitlement store backed by ``DATABASE_URL`` (sync SQLAlchemy)."""

    _sessionmaker = None

    def __init__(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.config import settings

        if SqlAlchemyEntitlementStore._sessionmaker is None:
            engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
            SqlAlchemyEntitlementStore._sessionmaker = sessionmaker(
                bind=engine, expire_on_commit=False, future=True
            )
        self._session_factory = SqlAlchemyEntitlementStore._sessionmaker

    def link_user_ids(self, user_ids: list[str]) -> None:
        if not user_ids:
            return
        with self._session_factory() as session, session.begin():
            self._resolve_canonical(session, user_ids)

    def get_entitlement(self, user_id: str, entitlement_id: str = "pro") -> Entitlement:
        from sqlalchemy import select

        from app.models.entitlement import EntitlementRecord, UserAliasRecord

        with self._session_factory() as session:
            alias = session.get(UserAliasRecord, user_id)
            canonical = alias.canonical_user_id if alias else user_id
            record = session.execute(
                select(EntitlementRecord).where(
                    EntitlementRecord.user_id == canonical,
                    EntitlementRecord.entitlement_id == entitlement_id,
                )
            ).scalar_one_or_none()
            if record is None:
                return Entitlement(
                    user_id=canonical,
                    entitlement_id=entitlement_id,
                    state=EntitlementState.NONE,
                )
            return self._to_entitlement(record)

    def apply_event(self, event: WebhookEvent) -> tuple[Entitlement, bool]:
        from datetime import datetime as _dt

        from sqlalchemy import select
        from sqlalchemy.exc import IntegrityError

        from app.models.entitlement import (
            EntitlementRecord,
            ProcessedEventRecord,
        )

        with self._session_factory() as session, session.begin():
            if session.get(ProcessedEventRecord, event.event_id) is not None:
                return self._read_locked(session, event), False
            # Claim the event id in a savepoint so a concurrent duplicate (the
            # unique-id constraint fires) is treated as a duplicate, not a 500.
            try:
                with session.begin_nested():
                    session.add(ProcessedEventRecord(event_id=event.event_id, created_at=_now()))
            except IntegrityError:
                return self._read_locked(session, event), False

            if not event.user_ids:
                return self._read_locked(session, event), False

            canonical = self._resolve_canonical(session, event.user_ids)
            record = session.execute(
                select(EntitlementRecord).where(
                    EntitlementRecord.user_id == canonical,
                    EntitlementRecord.entitlement_id == event.entitlement_id,
                )
            ).scalar_one_or_none()

            if (
                record is not None
                and event.event_timestamp_ms is not None
                and record.last_event_ts_ms is not None
                and event.event_timestamp_ms < record.last_event_ts_ms
            ):
                return self._to_entitlement(record), False

            if record is None:
                record = EntitlementRecord(user_id=canonical, entitlement_id=event.entitlement_id)
                session.add(record)

            record.state = event.state.value
            record.product_id = event.product_id
            record.store = event.store
            record.will_renew = event.will_renew
            record.expires_at = event.expires_at
            record.latest_event_id = event.event_id
            record.last_event_ts_ms = event.event_timestamp_ms
            record.updated_at = _now()
            session.flush()
            assert isinstance(record.updated_at, _dt)  # narrow for type checkers
            return self._to_entitlement(record), True

    # ---------------------------------------------------------------- helpers
    def _resolve_canonical(self, session, user_ids: list[str]) -> str:
        from app.models.entitlement import UserAliasRecord

        existing = [session.get(UserAliasRecord, uid) for uid in user_ids]
        canonical = next(
            (alias.canonical_user_id for alias in existing if alias is not None),
            user_ids[0],
        )
        for uid in user_ids:
            alias = session.get(UserAliasRecord, uid)
            if alias is None:
                session.add(UserAliasRecord(user_id=uid, canonical_user_id=canonical))
            elif alias.canonical_user_id != canonical:
                alias.canonical_user_id = canonical
        return canonical

    def _read_locked(self, session, event: WebhookEvent) -> Entitlement:
        from sqlalchemy import select

        from app.models.entitlement import EntitlementRecord, UserAliasRecord

        canonical = event.user_ids[0] if event.user_ids else "unknown"
        if event.user_ids:
            alias = session.get(UserAliasRecord, event.user_ids[0])
            if alias is not None:
                canonical = alias.canonical_user_id
        record = session.execute(
            select(EntitlementRecord).where(
                EntitlementRecord.user_id == canonical,
                EntitlementRecord.entitlement_id == event.entitlement_id,
            )
        ).scalar_one_or_none()
        if record is None:
            return Entitlement(
                user_id=canonical,
                entitlement_id=event.entitlement_id,
                state=EntitlementState.NONE,
            )
        return self._to_entitlement(record)

    @staticmethod
    def _to_entitlement(record) -> Entitlement:
        return Entitlement(
            user_id=record.user_id,
            entitlement_id=record.entitlement_id,
            state=EntitlementState(record.state),
            product_id=record.product_id,
            store=record.store,
            will_renew=record.will_renew,
            expires_at=record.expires_at,
            latest_event_id=record.latest_event_id,
            updated_at=record.updated_at,
        )
