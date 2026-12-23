"""CQRS messages and handler contract."""

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class CqrsMessage(BaseModel):
    """Base message for commands, queries and application events."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    uid: UUID = Field(default_factory=uuid4)


class Command[TOut](CqrsMessage):
    """Write-side request. One handler, may change state."""


class Query[TOut](CqrsMessage):
    """Read-side request. One handler, must not change state."""


class Event(CqrsMessage):
    """Application/integration event published after a use-case.

    Distinct from ``DomainEvent``: this message crosses the application
    boundary (other handlers, broker, outbox).
    """

    occurred_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))


class IHandler[TIn: CqrsMessage, TOut](ABC):
    """Handles one CQRS message type."""

    @abstractmethod
    async def handle(self, request: TIn) -> TOut:
        """Execute the use-case for ``request``."""
