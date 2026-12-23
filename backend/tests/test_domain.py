"""Domain kernel tests."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from kernel.domain.entity import AggregateRoot
from kernel.domain.events import DomainEvent
from kernel.domain.value_objects import DateTime, IdentityUUID, TimeDelta
from kernel.errors import Error, Errors


class _SampleErrors(Errors):
    """Catalog used by the aggregate warning test."""

    LOW_STOCK = Error(1, "Low stock")


def test_identity_roundtrip() -> None:
    """Identity serializes as a raw UUID."""
    identity = IdentityUUID.next_id()
    assert isinstance(identity.value, UUID)
    assert IdentityUUID.model_validate(identity.value) == identity
    assert identity.model_dump() == identity.value


def test_datetime_rejects_naive_value() -> None:
    """Naive datetimes must not be silently treated as UTC."""
    with pytest.raises(TypeError, match="timezone-aware"):
        DateTime.from_datetime(datetime(2026, 1, 1))


def test_entity_equality_uses_identity() -> None:
    """Two entities with the same uid are equal even if state differs."""
    uid = IdentityUUID.next_id()
    first = AggregateRoot(
        uid=uid,
        created_at=DateTime.from_datetime(datetime(2026, 1, 1, tzinfo=UTC)),
        updated_at=DateTime.from_datetime(datetime(2026, 1, 1, tzinfo=UTC)),
    )
    second = AggregateRoot(
        uid=uid,
        created_at=DateTime.from_datetime(datetime(2026, 1, 2, tzinfo=UTC)),
        updated_at=DateTime.from_datetime(datetime(2026, 1, 3, tzinfo=UTC)),
    )
    other = AggregateRoot(uid=IdentityUUID.next_id())

    assert first == second
    assert first != other
    assert len({first, second, other}) == 2  # pyright: ignore[reportUnhashable]


def test_datetime_utc_and_arithmetic() -> None:
    """DateTime stays in UTC and supports TimeDelta math."""
    now = DateTime.from_datetime(datetime(2026, 1, 1, tzinfo=UTC))
    later = now + TimeDelta.create(hours=2)
    assert later - now == TimeDelta.create(hours=2)
    assert now < later
    assert now.as_str() == "2026-01-01 00:00:00"


def test_timedelta_units() -> None:
    """TimeDelta converts units without truncating to int."""
    delta = TimeDelta.create(seconds=90)
    assert delta.as_minutes() == 1.5
    assert TimeDelta.zero() + delta == delta


def test_aggregate_releases_events_and_warnings() -> None:
    """Aggregate buffers are copied and cleared on release."""
    aggregate = AggregateRoot(uid=IdentityUUID.next_id())
    event = DomainEvent()
    warning = _SampleErrors.LOW_STOCK
    aggregate.register_event(event)
    aggregate.register_warning(warning)

    assert aggregate.get_events() == [event]
    assert aggregate.release_events() == [event]
    assert aggregate.release_events() == []
    assert aggregate.release_warnings() == [warning]
    assert aggregate.release_warnings() == []


def test_entity_does_not_touch_updated_at_on_load() -> None:
    """Loading an entity must not rewrite updated_at."""
    created = DateTime.from_datetime(datetime(2026, 1, 1, tzinfo=UTC))
    updated = DateTime.from_datetime(datetime(2026, 1, 2, tzinfo=UTC))
    entity = AggregateRoot(
        uid=IdentityUUID.next_id(),
        created_at=created,
        updated_at=updated,
    )
    assert entity.updated_at == updated
    entity.mark_updated()
    assert entity.updated_at > updated
