"""Application kernel tests."""

from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from kernel.application.cqrs import Command, Event, IHandler, Query
from kernel.application.mediator import HandlerRegistry, Mediator, handles
from modules.crm.application.input import ApplicationInput
from modules.runs.application.execution import GetRunItems, GetRunItemsHandler
from modules.runs.domain.repository import IRunRepository


def test_application_contract_describes_typed_input() -> None:
    schema = ApplicationInput.model_json_schema(mode="validation")
    properties = schema["properties"]
    assert {item["type"] for item in properties["opportunity"]["anyOf"]} == {
        "number",
        "null",
    }
    assert properties["currency_id"]["type"] == "string"
    assert "default" not in properties["currency_id"]
    assert (
        properties["contacts"]["minContains"]
        == properties["contacts"]["maxContains"]
        == 1
    )
    definitions = schema["$defs"]
    contact = definitions["ContactLinkInput"]["properties"]["contact"]
    assert {item["$ref"] for item in contact["anyOf"]} == {
        "#/$defs/ContactReferenceInput",
        "#/$defs/NewContactInput",
    }
    reference = definitions["ContactReferenceInput"]
    assert set(reference["properties"]) == {"id"}
    assert reference["additionalProperties"] is False
    custom = definitions["CustomFieldsInput"]
    assert custom["additionalProperties"] is True
    assert custom["properties"]["birth_certificates"]["uniqueItems"] is True
    assert {"grade", "children_enrolling", "signed_agreement"} <= set(
        custom["properties"]
    )


def test_application_contract_preserves_extensions_and_rejects_invalid_shapes() -> None:
    body = {
        "request_id": "contract",
        "title": "Application",
        "category_id": 1,
        "stage_id": "NEW",
        "contacts": [{"contact": {"id": 101}, "is_primary": True}],
        "custom_fields": {
            "grade": "G5",
            "extension": {"flag": False, "count": 0, "empty": None, "items": []},
        },
        "opportunity": 12.34,
    }
    parsed = ApplicationInput.model_validate(body)
    assert parsed.custom_fields.model_dump(exclude_unset=True) == body["custom_fields"]
    for fields in (
        {"opportunity": "12.34"},
        {"currency_id": None},
        {"created_at": None},
        {"custom_fields": {"children_enrolling": False}},
        {"custom_fields": {"birth_certificates": [1, 1]}},
        {"custom_fields": {"signed_agreement": True}},
        {"custom_fields": {"grade": "G99"}},
        {
            "contacts": [
                {"contact": {"id": 101, "first_name": "John"}, "is_primary": True}
            ]
        },
        {"contacts": [{"contact": {"comments": "No identity"}, "is_primary": True}]},
    ):
        with pytest.raises(ValidationError):
            ApplicationInput.model_validate({**body, **fields})
    ApplicationInput.model_validate(
        {**body, "contacts": [{"contact": {"first_name": None}, "is_primary": True}]}
    )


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
