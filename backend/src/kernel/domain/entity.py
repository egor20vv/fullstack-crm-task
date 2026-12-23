"""Entities and aggregate roots."""

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from kernel.domain.events import DomainEvent
from kernel.domain.rule import BusinessRule
from kernel.domain.value_objects import DateTime, IdentityUUID, ValueObject
from kernel.errors import Error


class Entity[TId: ValueObject = IdentityUUID](BaseModel):
    """Identifiable domain object with creation and update timestamps.

    ``updated_at`` is not touched on load. Call ``mark_updated`` from
    mutating methods of a concrete entity.
    """

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    uid: TId
    created_at: DateTime = Field(default_factory=DateTime.now)
    updated_at: DateTime = Field(default_factory=DateTime.now)

    def mark_updated(self) -> None:
        """Refresh ``updated_at`` after a state change."""
        self.updated_at = DateTime.now()

    def __eq__(self, other: object) -> bool:
        """Compare entities by type and identity, not by full state."""
        if other is self:
            return True
        if type(other) is not type(self):
            return NotImplemented
        return self.uid == other.uid

    def __hash__(self) -> int:
        """Hash by type and identity so entities can live in sets."""
        return hash((type(self), self.uid))


class AggregateRoot[TId: ValueObject = IdentityUUID](Entity[TId]):
    """Entity that is a consistency boundary and collects domain events."""

    _events: list[DomainEvent] = PrivateAttr(default_factory=list)
    _warnings: list[Error] = PrivateAttr(default_factory=list)

    def check_rule(self, rule: BusinessRule) -> None:
        """Validate a business rule and raise on violation."""
        rule.check()

    def register_event(self, event: DomainEvent) -> None:
        """Record a domain event to be published after commit."""
        self._events.append(event)

    def get_events(self) -> list[DomainEvent]:
        """Return a copy of collected events."""
        return self._events[:]

    def release_events(self) -> list[DomainEvent]:
        """Return collected events and clear the buffer."""
        events = self._events[:]
        self._events.clear()
        return events

    def register_warning(self, warning: Error) -> None:
        """Record a non-fatal warning."""
        self._warnings.append(warning)

    def release_warnings(self) -> list[Error]:
        """Return collected warnings and clear the buffer."""
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings
