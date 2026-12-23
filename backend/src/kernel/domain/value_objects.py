"""Reusable value objects."""

from datetime import UTC, datetime, timedelta
from typing import Self, overload
from uuid import UUID, uuid4

from pydantic import model_serializer, model_validator

from kernel.domain.dtos import DomainDTO


class ValueObject(DomainDTO):
    """Immutable value object compared by type and value."""


class SimpleValueObject[T](ValueObject):
    """Value object that wraps a single primitive ``value``."""

    value: T

    @model_validator(mode="before")
    @classmethod
    def _coerce_raw_value(cls, data: object) -> object:
        if isinstance(data, SimpleValueObject):
            return data
        if isinstance(data, dict):
            return data
        return {"value": data}

    @model_serializer
    def _serialize_value(self) -> T:
        return self.value


class IdentityUUID(SimpleValueObject[UUID]):
    """Entity identity backed by UUID4."""

    @classmethod
    def next_id(cls) -> Self:
        """Generate a new identity."""
        return cls(value=uuid4())


class DateTime(SimpleValueObject[datetime]):
    """UTC datetime with comparison and timedelta arithmetic."""

    _FORMAT: str = "%Y-%m-%d %H:%M:%S"

    @classmethod
    def now(cls) -> Self:
        """Create a value object for the current UTC time."""
        return cls(value=datetime.now(tz=UTC))

    @classmethod
    def from_datetime(cls, value: datetime) -> Self:
        """Create a value object from a datetime, normalizing to UTC."""
        return cls(value=_as_utc(value))

    @classmethod
    def from_timestamp(cls, timestamp: float) -> Self:
        """Create a value object from a UNIX timestamp."""
        return cls(value=datetime.fromtimestamp(timestamp, tz=UTC))

    @classmethod
    def from_milliseconds(cls, milliseconds: int) -> Self:
        """Create a value object from milliseconds since the epoch."""
        return cls.from_timestamp(milliseconds / 1000)

    @classmethod
    def from_str(cls, value: str, fmt: str = _FORMAT) -> Self:
        """Parse a UTC datetime string."""
        parsed = datetime.strptime(value, fmt).replace(tzinfo=UTC)
        return cls(value=parsed)

    def as_datetime(self) -> datetime:
        """Return the UTC datetime."""
        return self.value

    def as_timestamp(self) -> float:
        """Return the UNIX timestamp."""
        return self.value.timestamp()

    def as_str(self, fmt: str = _FORMAT) -> str:
        """Format the UTC datetime as a string."""
        return self.value.strftime(fmt)

    def __add__(self, other: "TimeDelta") -> Self:
        """Add a time delta."""
        _ensure_type(other, TimeDelta)
        return self.__class__(value=self.value + other.value)

    @overload
    def __sub__(self, other: "TimeDelta") -> Self: ...

    @overload
    def __sub__(self, other: "DateTime") -> "TimeDelta": ...

    def __sub__(self, other: object) -> "Self | TimeDelta":
        """Subtract a delta or another datetime."""
        if isinstance(other, TimeDelta):
            return self.__class__(value=self.value - other.value)
        if isinstance(other, DateTime):
            return TimeDelta(value=self.value - other.value)
        raise TypeError(f"Cannot subtract {type(other).__name__} from DateTime")

    def __lt__(self, other: object) -> bool:
        """Compare two datetimes."""
        return self.value < _ensure_type(other, DateTime).value

    def __le__(self, other: object) -> bool:
        """Compare two datetimes."""
        return self.value <= _ensure_type(other, DateTime).value

    def __gt__(self, other: object) -> bool:
        """Compare two datetimes."""
        return self.value > _ensure_type(other, DateTime).value

    def __ge__(self, other: object) -> bool:
        """Compare two datetimes."""
        return self.value >= _ensure_type(other, DateTime).value


class TimeDelta(SimpleValueObject[timedelta]):
    """Duration value object."""

    @classmethod
    def create(
        cls,
        *,
        milliseconds: float = 0,
        seconds: float = 0,
        minutes: float = 0,
        hours: float = 0,
        days: float = 0,
    ) -> Self:
        """Create a duration from calendar units."""
        return cls(
            value=timedelta(
                milliseconds=milliseconds,
                seconds=seconds,
                minutes=minutes,
                hours=hours,
                days=days,
            )
        )

    @classmethod
    def zero(cls) -> Self:
        """Return a zero duration."""
        return cls(value=timedelta())

    def as_timedelta(self) -> timedelta:
        """Return the raw timedelta."""
        return self.value

    def as_milliseconds(self) -> float:
        """Return the duration in milliseconds."""
        return self.value.total_seconds() * 1000

    def as_seconds(self) -> float:
        """Return the duration in seconds."""
        return self.value.total_seconds()

    def as_minutes(self) -> float:
        """Return the duration in minutes."""
        return self.value.total_seconds() / 60

    def as_hours(self) -> float:
        """Return the duration in hours."""
        return self.value.total_seconds() / 3600

    def __add__(self, other: "TimeDelta") -> Self:
        """Add two durations."""
        return self.__class__(value=self.value + _ensure_type(other, TimeDelta).value)

    def __sub__(self, other: "TimeDelta") -> Self:
        """Subtract two durations."""
        return self.__class__(value=self.value - _ensure_type(other, TimeDelta).value)

    def __lt__(self, other: object) -> bool:
        """Compare two durations."""
        return self.value < _ensure_type(other, TimeDelta).value

    def __le__(self, other: object) -> bool:
        """Compare two durations."""
        return self.value <= _ensure_type(other, TimeDelta).value

    def __gt__(self, other: object) -> bool:
        """Compare two durations."""
        return self.value > _ensure_type(other, TimeDelta).value

    def __ge__(self, other: object) -> bool:
        """Compare two durations."""
        return self.value >= _ensure_type(other, TimeDelta).value


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise TypeError("DateTime requires a timezone-aware datetime")
    return value.astimezone(UTC)


def _ensure_type[T](obj: object, expected: type[T]) -> T:
    if not isinstance(obj, expected):
        raise TypeError(f"Expected {expected.__name__}, got {type(obj).__name__}")
    return obj
