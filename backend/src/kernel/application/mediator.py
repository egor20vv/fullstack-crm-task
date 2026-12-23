"""In-process mediator on top of a DI container."""

from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, cast

from kernel.application.cqrs import Command, CqrsMessage, Event, IHandler, Query


type HandlerFactory = Callable[
    [type[IHandler[Any, Any]]], Awaitable[IHandler[Any, Any]]
]


class HandlerRegistry:
    """Maps CQRS message types to handler classes.

    Register handlers explicitly in the composition root. Auto-scanning
    the whole project is fragile and is intentionally not used.
    """

    def __init__(self) -> None:
        """Create an empty registry."""
        self._command_handlers: dict[type[CqrsMessage], type[IHandler[Any, Any]]] = {}
        self._event_handlers: dict[
            type[CqrsMessage], list[type[IHandler[Any, Any]]]
        ] = defaultdict(list)

    def register(
        self,
        message_type: type[CqrsMessage],
        handler_type: type[IHandler[Any, Any]],
    ) -> None:
        """Register a handler for a command, query or event."""
        if issubclass(message_type, Event):
            self._event_handlers[message_type].append(handler_type)
            return
        if message_type in self._command_handlers:
            raise ValueError(
                f"Handler for {message_type.__name__} is already registered"
            )
        self._command_handlers[message_type] = handler_type

    def register_handled(self, handler_type: type[IHandler[Any, Any]]) -> None:
        """Register a handler using its ``@handles`` marker.

        Args:
            handler_type: Handler class decorated with ``@handles``.

        Raises:
            ValueError: If ``@handles`` is missing.
        """
        message_type = getattr(handler_type, "handled_message", None)
        if message_type is None:
            raise ValueError(f"{handler_type.__name__} is not decorated with @handles")
        self.register(message_type, handler_type)

    def get_handler(self, message_type: type[CqrsMessage]) -> type[IHandler[Any, Any]]:
        """Return the single handler for a command or query."""
        try:
            return self._command_handlers[message_type]
        except KeyError as exc:
            raise LookupError(
                f"No handler registered for {message_type.__name__}"
            ) from exc

    def get_event_handlers(
        self, message_type: type[CqrsMessage]
    ) -> list[type[IHandler[Any, Any]]]:
        """Return handlers subscribed to an event. May be empty."""
        return list(self._event_handlers.get(message_type, []))


class HandlerDecorator(Protocol):
    """A handler decorator that preserves the concrete handler type."""

    def __call__[THandler: IHandler[Any, Any]](
        self, handler_cls: type[THandler], /
    ) -> type[THandler]:
        """Return the same concrete handler class."""
        ...


def handles(message_type: type[CqrsMessage]) -> HandlerDecorator:
    """Mark a handler class with the message it handles.

    The composition root registers the handler with
    ``HandlerRegistry.register_handled``. The marker is the source of
    the message type.
    """

    def decorator[THandler: IHandler[Any, Any]](
        handler_cls: type[THandler], /
    ) -> type[THandler]:
        handler_cls.handled_message = message_type  # type: ignore[attr-defined]
        return handler_cls

    return decorator


class IMediator(ABC):
    """Application bus for commands, queries and events."""

    @abstractmethod
    async def send[TOut](self, request: Command[TOut] | Query[TOut]) -> TOut:
        """Dispatch a command or query to its handler."""

    @abstractmethod
    async def publish(self, event: Event) -> None:
        """Publish an event to all registered handlers."""


class Mediator(IMediator):
    """Resolves handlers through a DI factory (dishka container.get)."""

    def __init__(self, resolve: HandlerFactory, registry: HandlerRegistry) -> None:
        """Create a mediator.

        Args:
            resolve: Async factory that returns a handler instance by type.
            registry: Mapping from messages to handler types.
        """
        self._resolve = resolve
        self._registry = registry

    async def send[TOut](self, request: Command[TOut] | Query[TOut]) -> TOut:
        """Dispatch a command or query to its single handler."""
        handler_type = self._registry.get_handler(type(request))
        handler = await self._resolve(handler_type)
        return cast(TOut, await handler.handle(request))

    async def publish(self, event: Event) -> None:
        """Dispatch an event to every registered handler."""
        for handler_type in self._registry.get_event_handlers(type(event)):
            handler = await self._resolve(handler_type)
            await handler.handle(event)
