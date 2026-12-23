"""Application kernel tests."""

from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from kernel.application.cqrs import Command, Event, IHandler, Query
from kernel.application.mediator import HandlerRegistry, Mediator, handles
from modules.runs.application.execution import GetRunItems, GetRunItemsHandler
from modules.runs.domain.repository import IRunRepository


async def test_history_projects_names_from_original_saved_snapshots():
    original = {"title": "Student: Ray Sam", "comments": None, "custom_fields": {}}
    delivery = {
        "result": {"outcome": "AUTO_MERGED", "before": {"1011": original}, "after": {}}
    }
    repository = AsyncMock(spec=IRunRepository)
    repository.items.return_value = [delivery]
    result = await GetRunItemsHandler(cast(IRunRepository, repository)).handle(
        GetRunItems(run_id=uuid4())
    )
    projected = result[0]["result"]["before"]["1011"]
    assert projected["student_identity"]["value"] == "Ray Sam"
    assert projected["student_identity"]["source"] == "title"
    assert result[0]["result"]["outcome"] == "AUTO_MERGED"
    assert "student_identity" not in original


class PingQuery(Query[str]):
    """Sample query."""


class BoomCommand(Command[None]):
    """Sample command without a handler."""


@handles(PingQuery)
class PingHandler(IHandler[PingQuery, str]):
    """Returns a fixed payload."""

    async def handle(self, request: PingQuery) -> str:
        """Return pong."""
        del request
        return "pong"


class NotedEvent(Event):
    """Sample application event."""


@handles(NotedEvent)
class NoteEventHandler(IHandler[NotedEvent, None]):
    """Records that an event was handled."""

    def __init__(self) -> None:
        self.seen: list[NotedEvent] = []

    async def handle(self, request: NotedEvent) -> None:
        """Remember the event."""
        self.seen.append(request)


class UndecoratedHandler(IHandler[PingQuery, str]):
    """Handler without ``@handles``."""

    async def handle(self, request: PingQuery) -> str:
        """Return pong."""
        del request
        return "pong"


async def _resolve(handler_type: type[IHandler[Any, Any]]) -> IHandler[Any, Any]:
    return handler_type()


@pytest.mark.asyncio
async def test_mediator_sends_to_registered_handler() -> None:
    """Mediator resolves a command/query handler from the registry."""
    registry = HandlerRegistry()
    registry.register_handled(PingHandler)
    mediator = Mediator(_resolve, registry)

    assert await mediator.send(PingQuery()) == "pong"


@pytest.mark.asyncio
async def test_mediator_requires_handler() -> None:
    """Missing handler is a lookup error, not a silent no-op."""
    mediator = Mediator(_resolve, HandlerRegistry())
    with pytest.raises(LookupError):
        await mediator.send(BoomCommand())


def test_register_handled_requires_decorator() -> None:
    """Composition root must not silently register an unmarked handler."""
    registry = HandlerRegistry()
    with pytest.raises(ValueError, match="@handles"):
        registry.register_handled(UndecoratedHandler)


@pytest.mark.asyncio
async def test_mediator_publishes_event_to_handlers() -> None:
    """Event handlers are resolved and invoked in registration order."""
    handler: NoteEventHandler = NoteEventHandler()

    async def resolve(handler_type: type[IHandler[Any, Any]]) -> IHandler[Any, Any]:
        assert handler_type is NoteEventHandler
        return handler

    registry = HandlerRegistry()
    registry.register_handled(NoteEventHandler)
    mediator = Mediator(resolve, registry)
    event = NotedEvent()

    await mediator.publish(event)
    assert handler.seen == [event]
